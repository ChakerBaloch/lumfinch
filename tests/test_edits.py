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

    def pages(self, tabs):
        return {t: self.page(t) for t in tabs}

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

    def test_a_change_that_may_have_been_made_is_not_called_a_failure(self):
        class Refused(Exception):
            refused = True
        for e, wanted in ((ConnectionError("reset"), edits.Unsure), (Refused("no"), Refused)):
            g = Google()
            with mock.patch.object(g, "call", side_effect=e), self.assertRaises(wanted):
                edits.run(g, "Plan", [step("space_groups")])
        g = Google()
        g.page = mock.Mock(side_effect=[g.page("Plan"), ConnectionError("reset")])
        with self.assertRaisesRegex(edits.Unsure, "was made"):
            edits.run(g, "Plan", [step("space_groups")])

    @staticmethod
    def page(rows, merges=()):
        raw = fixture.grid(rows).sheet
        size = {"rowCount": 40, "columnCount": max(map(len, rows))}
        return edits.Page({**raw, "merges": list(merges), "properties": {"title": "Plan", "sheetId": 1, "gridProperties": size}})

    def test_text_that_google_would_change_is_stored_as_it_is(self):
        def sent(value, *there):
            page = self.page([["Name", "Code"], *([f"p{i}", x] for i, x in enumerate(there))])
            return next(iter(edits.compile_plan(page, [step("set_values", rows={"numbers": [2]}, column="Code", value=value)]).requests[0]))
        for value in ("02139", "+15551234567", "+IMPORTDATA(A2)", "-A1"):
            self.assertEqual(sent(value, "x", "y"), "updateCells", value)
        for value in ("-5", "+5", "-$1,200.50", "12", "0.5", "0"):
            self.assertEqual(sent(value, 7, 8), "pasteData", value)
        self.assertFalse(edits.typed_ok("02139", {"v": {"numberValue": 2139}, "e": {"numberValue": 2139}, "t": "2139", "k": "number"}))

    def test_new_values_can_be_sorted(self):
        steps = [step("add_entry", values={"Name": "Cy", "Cost": 2}), step("sort", by="Cost")]
        for rows, ok in (([["Ben", 1], ["Cy", 2], ["Ana", 3]], True), ([["Ben", 1], ["Cy", 9], ["Ana", 3]], False),
                         ([["Ben", 1], ["Cy", 2], ["Cy", 2]], False), ([["Ben", 1], ["Cy", 2]], False)):
            edit = edits.compile_plan(self.page([["Name", "Cost"], ["Ana", 3], ["Ben", 1]]), steps)
            self.assertEqual(not edits.differences(edit, self.page([["Name", "Cost"], *rows])), ok, rows)

    def test_merged_headings_are_still_found_after_rows_move(self):
        rows = [["Time", "Name", "Status"], ["Mon"], ["9", "Ana", "Yes"], ["Tue"], ["9", "Ben", "Yes"], ["Wed"], ["9", "Mia", "Yes"]]
        merges = [{"startRowIndex": r, "endRowIndex": r + 1, "startColumnIndex": 0, "endColumnIndex": 3} for r in (1, 3, 5)]
        page = self.page(rows, merges)
        edits.compile_plan(page, [step("space_groups"), step("style", rows="groups", bold=True)])
        self.assertEqual([r[0]["t"] for r in page.rows if r and r[0].get("want")], ["Mon", "Tue", "Wed"])
        edits.compile_plan(page, [step("remove_blank_rows")])
        self.assertEqual([m["startRowIndex"] for m in page.merges], [1, 3, 5])
        self.assertEqual([m["startRowIndex"] for m in merges], [1, 3, 5])       # what was passed in is untouched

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

    def test_a_reused_plan_that_was_wrong_is_forgotten_and_others_are_kept(self):
        saved = lambda: len(json.loads((self.ws / ".agent/plans.json").read_text()))      # noqa: E731
        self.reply(steps=[step("space_groups")])
        self.session.handle("space after each session in plan")
        self.reply(steps=[step("borders")])
        self.session.handle("lines in plan")
        self.session.handle("space after each session in plan")
        self.assertEqual((saved(), len(self.plans)), (2, 2))
        self.reply("agent", corrected=True)
        self.session.handle("no, not in plan")
        self.assertEqual(saved(), 1)
        n = len(self.plans)
        self.session.handle("lines in plan")
        self.assertEqual(len(self.plans), n)        # the good one still works without a model
        self.reply("agent")
        self.session.handle("make plan nice")
        self.reply("agent", corrected=True)
        self.session.handle("that is wrong, plan")  # about the agent's work, so no saved plan is to blame
        self.assertEqual(saved(), 1)

    def test_the_agent_hears_that_a_change_may_already_be_there(self):
        real = self.google.page
        self.google.page = lambda tab: real(tab) if not self.google.sent else (_ for _ in ()).throw(ConnectionError("reset"))
        self.reply(steps=[step("space_groups")])
        self.session.handle("space after each session in plan")
        self.assertIn("Never do it a second time", self.agent_calls[0])
        self.assertEqual(len(self.google.sent), 1)

    def test_replacing_many_cells_needs_a_yes(self):
        rows = [["Name", "Status"], *([f"p{i}", "No"] for i in range(30))]
        self.session.planner.sheet = google = Google(rows)
        self.reply(steps=[step("set_values", rows="data", column="Status", value="Yes")])
        with mock.patch.object(agent, "ask", return_value="no") as ask:
            self.session.handle("everyone said yes in plan")
            self.assertEqual((ask.call_count, google.sent), (1, []))
        with mock.patch.object(agent, "ask", return_value="yes"):
            self.session.handle("everyone said yes in plan")
        self.assertEqual(len(google.sent), 1)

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
