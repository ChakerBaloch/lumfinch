"""Runs edits against a small imitation of Google Sheets, including one that misbehaves."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "agent")]
import agent  # noqa: E402
import edits  # noqa: E402
import fixture  # noqa: E402
import planner  # noqa: E402

ROWS = [["Time", "Name", "Status", "Email"], ["**Session 1"], ["9:00", "Ana", "Yes", "ana@x.org"], ["9:30", "Ben", "No", "ben@x.org"],
        ["**Session 2"], ["10:00", "Mia", "Yes", "mia@x.org"], ["10:30", "Mia B", "No", "miab@x.org"]]


class Google:
    """Understands the few requests used here. `also` is something that goes wrong on every change."""
    def __init__(self, rows=ROWS, also=None):
        self.tab, self.also, self.sent = fixture.grid(rows).sheet, also, []
        self.tab["properties"] = {"title": "Plan", "sheetId": 1, "gridProperties": {"rowCount": 40, "columnCount": 4}}
        self.rows = self.tab["data"][0]["rowData"]

    def info(self):
        return {"tabs": [{"tab": self.tab["properties"]["title"]}, {"tab": "Budget"}, {"tab": "Old", "hidden": True}]}

    def page(self, tab):
        return copy.deepcopy(self.tab)

    def call(self, method, path="", **kw):
        if method == "GET":
            return {"sheets": []}
        self.sent.append(kw["json"]["requests"])
        for r in kw["json"]["requests"]:
            (name, body), = r.items()
            rng = body.get("range", {})
            if name == "insertDimension":
                self.rows[rng["startIndex"]:rng["startIndex"]] = [{} for _ in range(rng["endIndex"] - rng["startIndex"])]
            elif name == "deleteDimension":
                del self.rows[rng["startIndex"]:rng["endIndex"]]
            elif name == "pasteData":
                at, v = body["coordinate"], body["data"]
                self.rows[at["rowIndex"]]["values"][at["columnIndex"]].update(
                    userEnteredValue={"stringValue": v}, effectiveValue={"stringValue": v}, formattedValue=v)
            elif name == "repeatCell" and body["cell"]:
                for row in self.rows[rng["startRowIndex"]:rng["endRowIndex"]]:
                    for x in row.get("values", [])[rng["startColumnIndex"]:rng["endColumnIndex"]]:
                        x.setdefault("userEnteredFormat", {}).update(copy.deepcopy(body["cell"]["userEnteredFormat"]))
        if self.also:
            self.also(self.rows)

    def names(self):
        return [(r.get("values") or [{}])[0].get("formattedValue", "") for r in self.rows]


def step(op, **args):
    return {"op": op, "args": args}


class EditsTest(unittest.TestCase):
    def test_blank_rows_go_after_each_group_once(self):
        g = Google()
        done = edits.run(g, "Plan", [step("space_groups")])
        self.assertEqual(g.names(), ["Time", "Session 1", "9:00", "9:30", "", "Session 2", "10:00", "10:30"])
        self.assertEqual((done["entries"], done["checked"]), (4, True))
        edits.run(g, "Plan", [step("space_groups")])
        self.assertEqual(len(g.sent), 1)        # nothing left to do, nothing sent

    def test_a_known_value_keeps_the_spelling_of_the_page(self):
        def page():
            return edits.Page(fixture.grid([["Who", "Chore"], ["Sam", "Dishes"], ["Lily", "Laundry"], ["Sam", "Trash"], ["", "Garden"]]).sheet)
        sams = {"where": {"column": "Who", "is": "Sam"}}

        def who(rows, value):
            e = edits.Edit(page())
            e.do(step("set_values", rows=rows, column="Who", value=value))
            return [e.page.rows[r][0]["t"] for r in e.page.of("data")], e.facts[0]
        self.assertEqual(who(sams, "lily"), (["Lily", "Lily", "Lily", ""], "set Who to “Lily” for 2 entries"))
        self.assertEqual(who(sams, "Rosa")[0], ["Rosa", "Lily", "Rosa", ""])      # new here: as it was said
        self.assertEqual(who(sams, "SAM")[0], ["SAM", "Lily", "SAM", ""])         # all of them respelled on purpose
        e = edits.Edit(page())
        e.do(step("add_entry", values={"Who": "lily", "Chore": "Vacuum"}))
        self.assertIn("Lily", [x[0]["t"] for x in e.page.rows[-2:]])

    def test_damage_is_noticed(self):
        for harm in (lambda rows: rows[2]["values"][1].clear(), lambda rows: rows.pop(3),
                     lambda rows: rows[2]["values"][1].update(userEnteredFormat={"textFormat": {"strikethrough": True}}),
                     lambda rows: rows[2]["values"][3].update(effectiveValue={"errorValue": {"type": "REF"}})):
            with self.assertRaises(edits.Mismatch):
                edits.run(Google(also=harm), "Plan", [step("space_groups")])

    def test_one_means_one(self):
        g = Google()
        with self.assertRaisesRegex(edits.EditError, "2 entries match"):
            edits.run(g, "Plan", [step("set_values", rows={"where": {"column": "Name", "contains": "mia"}}, column="Status", value="No", one=True)])
        self.assertEqual(g.sent, [])
        edits.run(g, "Plan", [step("set_values", rows={"where": {"column": "Name", "is": "mia"}}, column="Status", value="No", one=True)])
        self.assertEqual(g.rows[5]["values"][2]["formattedValue"], "No")

    def test_removing_needs_a_yes_and_never_takes_headings(self):
        g, ask = Google(), mock.Mock(return_value=False)
        ben = step("delete_rows", rows={"where": {"column": "Name", "is": "Ben"}})
        self.assertIsNone(edits.run(g, "Plan", [ben], ask))
        self.assertIn("Ben", ask.call_args[0][0][0])
        self.assertEqual(g.sent, [])
        self.assertIsNotNone(edits.run(g, "Plan", [ben], lambda _: True))
        self.assertNotIn("9:30", g.names())
        with self.assertRaises(edits.EditError):
            edits.run(g, "Plan", [step("delete_rows", rows="groups")], lambda _: True)

    def test_unsafe_or_unknown_steps_are_refused(self):
        for bad in (step("explode"), step("style", rows="data"), step("style", rows="data", bold=True, evil=1), step("space_groups", rows=99),
                    step("set_values", rows="data", column="Status", value="=1+1"), step("sort", by="Nope"), {"op": "sort", "args": "x"},
                    step("insert_rows", row=999)):
            g = Google()
            with self.assertRaises(edits.EditError, msg=bad):
                edits.run(g, "Plan", [bad])
            self.assertEqual(g.sent, [])

    def test_outline_holds_no_names_or_addresses(self):
        text = json.dumps(edits.Page(Google(ROWS + ROWS[2:4]).page("Plan")).outline())
        self.assertIn("Session 2", text)
        for private in ("Ana", "Ben", "@"):
            self.assertNotIn(private, text)


class RoutingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws, self.google, self.plans, self.agent_calls = Path(tmp.name), Google(), [], []
        self.session = agent.Session(self.ws, chat=True)
        self.session.planner = planner.Planner(self.google, self.ws / ".agent" / "plans.json")

        def plan(prompt, *_, **kw):
            self.plans.append(prompt)
            if kw:
                return (self.found.pop(0) if isinstance(self.found, list) else self.found), ""
            return copy.deepcopy(self.answer), "" if self.answer else "usage limit"

        def step_(prompt, *_):
            self.agent_calls.append(prompt)
            return {"status": "done", "summary": "ok", "made_progress": True, "strategy": "", "understanding": "", "next_step": "",
                    "next_effort": "low", "lesson": "", "corrected": False, "learned": [], "question": ""}, "T", ""
        for name, fake in (("run_plan", plan), ("run_step", step_)):
            p = mock.patch.object(agent, name, fake)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.dict("os.environ", SHEET_ID="X"), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def reply(self, route="edit", steps=(), **kw):
        self.answer = {"route": route, "page": "Plan", "understanding": "u", "reply": "Done.", "question": "", "guides": [], "columns": [], "allow": [], "change_columns": [], "standalone": True,
                       "corrected": False, "steps": [{"op": s["op"], "args": json.dumps(s["args"])} for s in steps], **kw}

    def test_edit_needs_one_small_call_then_none(self):
        self.reply(steps=[step("space_groups")])
        self.assertTrue(self.session.handle("space after each session in plan"))
        self.session.planner.sheet = again = Google()
        self.assertTrue(self.session.handle("Space after each session in  plan"))
        self.assertEqual((len(self.plans), len(self.agent_calls), len(again.sent)), (1, 0, 1))
        self.assertNotIn("ana@x.org", self.plans[0])
        self.reply(steps=[], route="agent", corrected=True)
        self.session.handle("no, not in plan")
        self.assertEqual(json.loads((self.ws / ".agent/plans.json").read_text()), {})

    def test_named_people_are_never_kept_in_plans(self):
        self.reply(steps=[step("style", rows={"where": {"column": "Name", "is": "Ana"}}, bold=True)])
        self.session.handle("make ana bold in plan")
        self.assertFalse((self.ws / ".agent/plans.json").exists())

    def test_plain_commands_need_no_model(self):
        self.assertTrue(self.session.handle("Insert two rows below row 3 please") is not None)
        self.session.handle("in plan")      # two pages are visible, so the first needed the planner
        self.session.planner.last_page = "Plan"
        n = len(self.plans)
        self.assertTrue(self.session.handle("insert two rows below row 3"))
        self.assertEqual(len(self.plans), n)

    answer, found = {}, {}

    def test_questions_see_only_the_columns_they_need(self):
        self.reply("look", columns=["Name", "Status"])
        self.found = {"answered": True, "answer": "Ben and Mia B."}
        self.assertTrue(self.session.handle("who said no in plan"))
        self.assertIn("Status: No = 2, Yes = 2", self.plans[1])
        self.assertIn("Ben | No", self.plans[1])
        self.assertNotIn("@", self.plans[1])
        self.assertEqual(self.agent_calls, [])
        self.found = [{"answered": False, "answer": ""}, {"code": "answer(f'{len(page.entries)} people')", "reply": "", "cannot": ""}]
        self.assertTrue(self.session.handle("what is the average in plan"))
        self.assertEqual(self.session.history[-1][1], "4 people")

    def write(self, *codes):
        self.found = [{"code": c, "reply": "Done.", "cannot": ""} for c in codes]

    GAPS = "for r in page.entries:\n    if r['Status'] == 'No' and r.above.kind != 'blank':\n        r.insert_above()\n"

    def test_unfamiliar_requests_get_a_program_and_reuse_it(self):
        self.reply("program", allow=["blank_rows"], columns=["Status"])
        self.write(self.GAPS)
        self.assertTrue(self.session.handle("a gap before everyone who said no in plan"))
        self.assertEqual(self.google.names(), ["Time", "Session 1", "9:00", "", "9:30", "Session 2", "10:00", "", "10:30"])
        self.assertNotIn("@", self.plans[1])
        self.session.planner.sheet = again = Google()
        self.assertTrue(self.session.handle("a gap before everyone who said no in plan"))
        self.assertEqual((len(self.plans), len(self.agent_calls), again.names().count("")), (2, 0, 2))

    def test_a_program_gets_its_error_back_and_then_the_agent_takes_over(self):
        self.reply("program", allow=["blank_rows"])
        self.write("page.nonsense", self.GAPS)
        self.assertTrue(self.session.handle("gap before no in plan"))
        self.assertIn(".nonsense is not available", self.plans[2])
        self.write(*["page.entries[0].delete()"] * 3)
        self.session.handle("another gap in plan")
        self.assertIn("does not call for this: remove entries", self.plans[-1])
        self.assertEqual((len(self.agent_calls), len(self.google.sent)), (1, 1))

    def test_programs_naming_people_are_not_kept(self):
        self.reply("program", allow=["looks"])
        self.write("[r.style(bold=True) for r in page.entries if r['Name'] == 'Ana']")
        self.assertTrue(self.session.handle("make ana stand out in plan"))
        self.assertFalse((self.ws / ".agent/plans.json").exists())

    def test_running_totals_are_not_counted_twice(self):
        for total in (100, 160):
            agent.log_usage(self.ws, "T", stage="agent", ai="chatgpt", input=total, cached=0, output=1)
        rows = [json.loads(x) for x in (self.ws / ".agent/usage.jsonl").read_text().splitlines()]
        self.assertEqual([r["input"] for r in rows], [100, 60])

    def test_a_longer_page_name_wins_only_if_all_of_it_was_said(self):
        pages = ["Faculty", "Faculty roster", "Rent list 2027", "Rent list 2027 sums"]
        for words, right in (("in faculty roaster add a row", ["Faculty roster"]), ("make faculty nicer", ["Faculty"]),
                             ("Rent list 2027: I manage these", ["Rent list 2027"]), ("rent list 2027 sums is off", ["Rent list 2027 sums"]),
                             ("Rent list 2027 so I see what is late", ["Rent list 2027"]), ("Rent list 2027 is hard to read", ["Rent list 2027"]),
                             ("rent list 2027 sum is off", ["Rent list 2027 sums"])):
            self.assertEqual(planner.named_pages(words, pages), right, words)

    def test_agent_gets_its_guides_and_hears_of_quick_edits(self):
        self.reply(steps=[step("space_groups")])
        self.session.handle("space after each session in plan")
        self.reply("agent", guides=["fix-sheet"])
        self.session.handle("why is plan wrong")
        self.assertIn("skills/fix-sheet/SKILL.md (already opened", self.agent_calls[0])
        self.assertIn("added 1 blank row", self.agent_calls[0])
        self.session.handle("and now plan")
        self.assertNotIn("already opened", self.agent_calls[1])

    def test_a_failed_check_goes_to_the_agent(self):
        self.google.also = lambda rows: rows[2]["values"][1].clear()
        self.reply(steps=[step("space_groups")])
        self.session.handle("space after each session in plan")
        self.assertIn("the check found differences", self.agent_calls[0])

    def test_questions_are_asked_and_used_up_plans_reported(self):
        self.reply("ask", question="Which?")
        with mock.patch.object(agent, "ask", return_value="the second"):
            self.session.handle("change plan")
        self.assertIn("They answered: the second", self.plans[1])
        self.answer = None
        self.assertFalse(self.session.handle("change plan now"))
        self.assertTrue(self.session.used_up)

    def test_pages_are_found_despite_typing_mistakes(self):
        pages = ["Faculty", "Faculty roster", "Budget"]
        self.assertEqual(planner.named_pages("In Faculty roaster introduce a row", pages), ["Faculty roster"])
        self.assertEqual(planner.named_pages("fix the budgett", pages), ["Budget"])
        self.assertEqual(planner.named_pages("make it nice", pages), [])
        for text, want in {"add a row to this sheet": [], "in sheet 1 add a row": ["Sheet1"], "Sheet1 please": ["Sheet1"], "in sheet2": ["Sheet2"]}.items():
            self.assertEqual(planner.named_pages(text, ["Sheet1", "Sheet2", "Plan"]), want, text)

    def test_ordinary_words_do_not_move_to_another_page(self):
        desk = self.session.planner
        desk.last_page = "Plan"
        desk.look("is this within budget")
        self.assertEqual((list(desk.pages), desk.sure), (["Plan", "Budget"], False))
        desk.look("make the headings bold in this sheet")
        self.assertEqual((list(desk.pages), desk.sure), (["Plan"], True))

    def test_only_fitting_lessons_are_told(self):
        lessons = [f"Sheet{i} stores dates as numbers" for i in range(9)] + ["Invoice totals exclude shipping costs"]
        self.assertEqual(agent.relevant(lessons, "why are the invoice totals wrong"), lessons[-1:])


if __name__ == "__main__":
    unittest.main()
