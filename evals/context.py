"""Does a short state do as well as the whole conversation? Two requests in a row, both handled by the full agent, on a temporary page.

  context.py short|whole     prints what each request used and whether the second one was carried out
"""
import contextlib
import io
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "agent"), str(HERE.parent / "tools")]
import agent  # noqa: E402
import design_cases  # noqa: E402
import models  # noqa: E402
import sheet  # noqa: E402

mode, tag = sys.argv[1], f"zz test {random.randrange(10**5)}"
s, new = sheet.connect(), f"{tag} summary"
first = {t["tab"] for t in s.info()["tabs"]}
ws = Path(tempfile.mkdtemp())
try:
    s.add_tab(tag)
    s.write(f"'{tag}'!A1", design_cases.DEV["deals"]["rows"])
    session = agent.Session(ws, models.find(os.environ.get("EVAL_AI", "chatgpt")), chat=True)
    session.fresh = mode == "short"
    agent.ask = lambda q: None
    for i, words in enumerate([f'Make a new page called "{new}" from the page "{tag}": number of deals and total value for each stage, with one chart.',
                               "On the summary page you just made, add the same two numbers for each rep below, in the same style."]):
        start, seen = time.time(), len((ws / ".agent/usage.jsonl").read_text().splitlines()) if i else 0
        agent.REQUEST = str(i)
        with contextlib.redirect_stdout(io.StringIO()):
            ok = session.pursue(words)
        use = [json.loads(x) for x in (ws / ".agent/usage.jsonl").read_text().splitlines()][seen:]
        add = lambda k: sum(x.get(k) or 0 for x in use)     # noqa: E731
        text = json.dumps(s.read(f"'{new}'")) if any(t["tab"] == new for t in s.info()["tabs"]) else ""
        done = all(w in text for w in (["Won", "Lost", "Offer sent"] if not i else ["Won", "Ana Ruiz", "Tom Hale", "Mei Lin"]))
        print(json.dumps({"mode": mode, "request": i + 1, "finished": bool(ok), "carried_out": done, "calls": add("calls"), "new": add("input") - add("cached"),
                          "cached": add("cached"), "output": add("output"), "seconds": round(time.time() - start, 1)}), flush=True)
finally:
    gone = [t["sheetId"] for t in s.info()["tabs"] if t["tab"].startswith(tag) and t["tab"] not in first]
    if gone:
        s.call("POST", ":batchUpdate", json={"requests": [{"deleteSheet": {"sheetId": i}} for i in gone]})
