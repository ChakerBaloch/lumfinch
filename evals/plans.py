#!/usr/bin/env python3
"""Checks the small planning call: is a request sent the right way, and are the steps the right ones?

Every plan that edits is also tried in memory on a practice page. One small model call per case.
"""
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "agent"), str(HERE.parent / "tools")]
import agent  # noqa: E402
import edits  # noqa: E402
import fixture  # noqa: E402
import planner  # noqa: E402

ROSTER = {"title": "Conference", "tabs": {"Faculty roster": [
    ["Time", "Topic", "Faculty", "Response", "Paid", "Email"],
    ["**Session 1: Leukemia"], ["8:15", "AML", "Ana Ruiz", "Accepted", 120, "ana@example.com"], ["8:35", "ALL", "Ben Cole", "Pending", 80, "ben@example.com"],
    ["**Session 2: Lymphoma"], ["9:00", "Indolent", "Mia Tan", "Declined", 200, "mia@example.com"], ["9:20", "Aggressive", "Omar Haddad", "Accepted", 95, "omar@example.com"],
    ["**Session 3: Cases"], ["10:00", "Case 1", "Lena Fox", "Pending", 0, "lena@example.com"], ["10:20", "Case 2", "", "", 0, ""]],
    "Budget": [["Item", "Cost"], ["Room", 900], ["Food", 450]]}}
# words, allowed routes, steps expected (None: any), something the arguments must contain
CASES = [
    ("In Faculty roaster introduce an empty row after each session for better view.", "edit", ["space_groups"], ""),
    ("faculty roster: make the headings bold and blue", "edit", ["style"], "header"),
    ("in the faculty roster mark ben cole as accepted", "edit", ["set_values"], "accepted"),
    ("faculty roster - color everyone who declined red", "edit", ["highlight", "style"], "declined"),
    ("add dr sam lee to session 2 in faculty roster at 9:40, topic mantle cell, pending", "edit", ["add_entry"], "sam lee"),
    ("remove lena fox from the faculty roster", "edit", ["delete_rows"], "lena"),
    ("faculty roster: sort by time please", "edit program", None, ""),
    ("i want little boxes to tick for who has arrived, new column in faculty roster", "edit", ["add_column", "checkboxes"], "arriv"),
    ("Faculty roster the letters are too small for me", "edit program design agent", None, ""),
    ("faculty roster hide the emails", "edit", ["hide_columns"], "email"),
    ("en faculty roster pon una fila vacía después de cada sesión", "edit", ["space_groups"], ""),
    ("make the response in faculty roster something you pick: Accepted, Pending, Declined", "edit", ["dropdown"], "pending"),
    ("faculty roster keep the top line visible when i scroll down", "edit", ["freeze_header"], ""),
    ("show paid as dollars in faculty roster", "edit", ["number_format"], "currency"),
    ("who has not answered yet in the faculty roster?", "look", [], ["Ben Cole", "Lena Fox"]),
    ("how many people accepted in faculty roster", "look", [], ["2", "two"]),
    ("faculty roster when does omar speak", "look", [], ["9:20"]),
    ("which talk in faculty roster has no speaker yet", "look", [], ["Case 2"]),
    ("what is mia's email, faculty roster", "look", [], ["mia@example.com"]),
    ("whats the total paid in the faculty roster", "look program agent", [], None),
    ("whats the phone number of ana in faculty roster", "look program agent ask", [], None),
    ("make the faculty roster look professional", "design", [], ""),
    ("faculty roster: I want to see at once who declined", "design edit", None, ""),
    ("can you tidy the faculty roster and put the number of people on top", "design", [], ""),
    ("faculty roster is a mess can u clean it up", "agent", [], ""),
    ("add a total of paid at the bottom of faculty roster", "program agent", [], ""),
    ("always put a blank row after each session in faculty roster", "agent", [], ""),
    ("no thats wrong, i meant the other thing in faculty roster", "agent ask", None, ""),
    ("make a dashboard from faculty roster for my boss", "agent", [], ""),
    ("get rid of the people who dont matter in faculty roster", "ask program agent", None, ""),
    ("undo that in faculty roster", "agent", [], ""),
    ("make the headings bold in faculty roster and tell me who declined", "program agent", [], ""),
    ("thank you so much dear", "reply", [], ""),
]


def one(case):
    words, routes, ops, contains = case
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "sheet.json"
        path.write_text(json.dumps(ROSTER))
        desk, start = planner.Planner(fixture.FixtureSheet(path), Path(d) / "plans.json"), time.time()
        desk.look(words)
        raw, error = agent.run_plan(desk.prompt(words), Path(d), agent.models.find(os.environ.get("AGENT_MODEL") or "chatgpt"))
        use = json.loads((Path(d) / ".agent" / "usage.jsonl").read_text().splitlines()[-1])
        if not raw:
            return False, f"{words}\n      no plan: {error[:200]}", use
        try:
            plan, why = desk.read(raw), ""
            if plan["route"] == "edit":
                why = "; ".join(edits.compile_plan(desk.pages[plan["page"]], plan["steps"]).facts)
        except (ValueError, KeyError, edits.EditError) as e:
            plan, why = {**raw, "route": raw["route"] + " (would go to the agent)"}, str(e)
        if plan["route"] == "look" and ops == []:
            found, _ = agent.run_plan(desk.excerpt(plan, words), Path(d), agent.models.find(os.environ.get("AGENT_MODEL") or "chatgpt"),
                                      instructions=planner.ANSWER, schema=planner.ANSWER_SCHEMA, stage="answer")
            why, right = f"needed {plan['columns']}: {found}", contains
            ok = "look" in routes and bool(found) and (not found["answered"] if right is None else found["answered"] and (
                any(x in found["answer"] for x in right) if routes == "look" and right[0] in ("2",) else all(x in found["answer"] for x in right)))
            return ok, f"{words}\n      {why}", use
        contains = contains if isinstance(contains, str) else ""
        did = [s["op"] for s in plan["steps"]] if plan["route"].startswith("edit") else []
        ok = plan["route"] in routes.split() and (ops is None or not ops or bool(did) and set(did) <= set(ops)) and \
            contains in json.dumps(plan["steps"], ensure_ascii=False).lower()
    return ok, f"{words}\n      {plan['route']} {json.dumps(plan['steps'], ensure_ascii=False)[:230] if did else plan['guides'] or plan['question'] or plan['reply']}" \
               f"\n      {why}", {**use, "seconds": round(time.time() - start, 1)}


if __name__ == "__main__":
    todo = [c for c in CASES if not sys.argv[1:] or any(a in c[0] for a in sys.argv[1:])]
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(one, todo))
    for ok, text, _ in results:
        if not ok or os.environ.get("SHOW_ALL"):
            print(f"{'PASS' if ok else 'FAIL'}  {text}")
    use = [u for *_, u in results]
    mid = lambda k: sorted(u.get(k, 0) for u in use)[len(use) // 2]      # noqa: E731
    print(f"{sum(ok for ok, *_ in results)} of {len(results)} right. Typical call: {mid('input'):,} tokens read "
          f"({mid('cached'):,} repeated), {mid('output'):,} written, {mid('seconds')} s")
