#!/usr/bin/env python3
"""Checks how well the agent understands loose requests, on practice sheets and in planning mode.

Automatic checks: did it open a guide that fits, did it ask only when it should, and in plain words?
Whether the reading itself is right is for a person to judge: compare `understood` with `want`.
Uses your ChatGPT plan, or the AI named in LUMFINCH_MODEL: one to three model calls per case.
"""
import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "agent"))
import agent  # noqa: E402


def guides_in(command):
    """Guides a shell command reads, including skills/{a,b}/SKILL.md."""
    found = re.findall(r"skills/(\{[^}]+\}|[\w-]+)/SKILL\.md", command)
    return {name.strip() for group in found for name in group.strip("{}").split(",")}


JARGON = re.compile(r"\b(tabs?|worksheets?|dropdowns?|check ?box(es)?|formulas?|KPIs?|metrics?|dashboards?|data validation|"
                    r"conditional|null|boolean|audit|preview|column [A-Z]|(?!Q[1-4]\b)[A-Z]{1,2}\d+|stored as text)\b")


MODEL = agent.models.find(os.environ.get("LUMFINCH_MODEL") or "chatgpt")


def one(case):
    """Run a single case in this process and print its result as JSON."""
    data = json.loads((HERE / "understanding.json").read_text())
    case = next(c for c in data["cases"] if c["name"] == case)
    workspace = Path(tempfile.mkdtemp())
    sheet = workspace.parent / f"{workspace.name}.json"
    sheet.write_text(json.dumps(data["sheets"][case["sheet"]]))
    os.environ.update(SHEET_FIXTURE=str(sheet), SHEET_ID="practice", SHEET_READ_ONLY="1")
    opened, reports, errors, start = set(), [], [], time.time()

    agent.show_command = lambda command: opened.update(guides_in(command))
    agent.ask = lambda _: None
    real = agent.run_step

    def step(*a):
        if reports and reports[-1]["status"] == "ask_user":
            raise KeyboardInterrupt     # a question ends the case
        out = real(*a)
        errors.append(out[2])
        if out[0]:
            reports.append(out[0])
        return out
    agent.run_step = step
    with contextlib.redirect_stdout(io.StringIO()), contextlib.suppress(KeyboardInterrupt):
        agent.run_goal(f"{agent.expand(case['say'])}\n\n{agent.PLAN}", workspace, model=MODEL, max_steps=3, timeout=240)
    last = reports[-1] if reports else {}
    asked = last.get("status") == "ask_user"
    fits = not case["guide"] or bool(opened & set(case["guide"]))
    shown = " ".join(str(last.get(k) or "") for k in ("understanding", "question", "summary"))
    jargon = sorted({m.group(0) for m in JARGON.finditer(shown) if m.group(0).lower() not in case["say"].lower()})
    print(json.dumps({"case": case["name"], "pass": bool(reports) and fits and asked == case["ask"] and not jargon,
                      "jargon": jargon, "error": errors[-1] if errors else "did not start", "said": case["say"],
                      "want": case["want"], "understood": last.get("understanding"), "asked": last.get("question") if asked else None,
                      "plan": last.get("summary"), "opened": sorted(opened), "seconds": round(time.time() - start)}, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", help="cases to run (default: all)")
    p.add_argument("--one", help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.one:
        return one(a.one)
    names = [c["name"] for c in json.loads((HERE / "understanding.json").read_text())["cases"]]
    waiting, running, passed, total = [n for n in names if not a.names or n in a.names], [], 0, 0
    if not waiting:
        sys.exit(f"cases: {', '.join(names)}")
    while waiting or running:
        while waiting and len(running) < 3:
            n = waiting.pop(0)
            running.append((n, subprocess.Popen([sys.executable, __file__, "--one", n], stdout=subprocess.PIPE, text=True)))
        n, proc = running.pop(0)
        out = proc.communicate()[0].strip().splitlines()
        r = json.loads(out[-1]) if out else {"case": n, "pass": False, "error": "crashed"}
        total, passed = total + 1, passed + r["pass"]
        print(f"\n{'PASS' if r.pop('pass') else 'FAIL'}  " + "\n      ".join(f"{k}: {v}" for k, v in r.items() if v), flush=True)
    print(f"\n{passed} of {total} passed the automatic checks. Read each 'understood' against its 'want'.")


if __name__ == "__main__":
    main()
