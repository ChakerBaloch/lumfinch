"""The designer, on pages from trades it was not written for. Nothing here uses a model or the network."""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "agent"), str(ROOT / "tests")]
import analyze  # noqa: E402
import edits  # noqa: E402
import layout  # noqa: E402
import state  # noqa: E402
import studio  # noqa: E402
from imitation import Google, entries, everything  # noqa: E402

PARTS = [["Part no", "Part", "Supplier", "City", "In stock", "Status", "Currency", "Remarks"]] + [
    [f"P-{i}", f"Valve {i}", s, c, i * 3, ["OK", "Low", "Out"][i % 3], "EUR", "check seal " * (i % 4)]
    for i, (s, c) in enumerate([("Kern", "Ulm"), ("Boro", "Lodz"), ("Kern", "Ulm"), ("Tavi", "Oulu"), ("Boro", "Lodz"), ("Tavi", "Oulu"), ("Kern", "Ulm"), ("Boro", "Lodz")])]
PETS = [["Pet", "Owner", "Kind", "Visit", "Vet"]] + [[f"Pet {i}", f"Owner {i}", ["cat", "dog"][i % 2], f"d:2027-03-{20 - i:02d}", ["Lee", "Roy", "Kim"][i % 3]] for i in range(9)]


def spec(**kw):
    return {"reader_task": "find things", "title": "Overview", "subtitle": "", "columns": [], "group_by": [], "order_by": [], "summary": [],
            "theme": "ocean", "reply": "Done.", "cannot": "", **kw}


def col(name, role, importance=2, **tones):
    return {"name": name, "role": role, "importance": importance, "tones": [{"value": k, "tone": v} for k, v in tones.items()]}


PARTS_SPEC = spec(columns=[col("Part", "label", 3), col("Status", "status", 3, Out="bad", Low="warn", OK="good")], group_by=["Supplier"],
                  summary=[{"label": "Out of stock", "how": "count_if", "column": "Status", "value": "Out"}])


class StudioTest(unittest.TestCase):
    def make(self, rows=PARTS, answers=(PARTS_SPEC,), formulas=None, more=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.google, self.calls, answers = Google({"Page": rows, **(more or {})}, formulas), [], list(answers)

        def call(prompt, instructions, schema, stage, image):
            self.calls.append((stage, prompt))
            return (json.loads(json.dumps(answers.pop(0))), "") if answers else (None, "usage limit")
        self.answers = answers
        return studio.Studio(self.google, Path(tmp.name), call)

    def shape(self):
        p = edits.Page(self.google.page("Page"))
        return p, [p.kind(r) for r in range(p.last() + 1)]

    def test_one_call_designs_a_page_and_keeps_every_entry(self):
        s = self.make()
        before = entries(self.google.page("Page"))
        done = s.design("Page", "make this easy to use", "redesign")
        self.assertEqual([c[0] for c in self.calls], ["design"])
        self.assertEqual(entries(self.google.page("Page")), before)
        p, kinds = self.shape()
        self.assertEqual(kinds.count("group"), 3)
        self.assertEqual(p.rows[0][0]["t"], "Overview")
        self.assertIn("Kern   ·   City: Ulm", [p.rows[r][0]["t"] for r in p.of("group")])      # what follows from the supplier is said once
        self.assertTrue(done["facts"])

    def test_a_title_stays_when_the_column_of_the_headings_steps_aside(self):
        rows = [["Our animals"], []] + [[r[4], *r[:4]] for r in sorted(PETS[1:], key=lambda r: r[4])]
        rows.insert(2, ["Vet", "Pet", "Owner", "Kind", "Visit"])
        s = self.make(rows=rows, answers=[spec(group_by=["Vet"])])
        start = everything(self.google.page("Page"))
        s.design("Page", "the vet is repeated all the time", "structure")
        p, kinds = self.shape()
        self.assertEqual((p.rows[0][0]["t"], kinds.count("group")), ("Our animals", 3))
        self.assertTrue(self.google.page("Page")["data"][0]["columnMetadata"][p.column("Vet")]["hiddenByUser"])
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(everything(self.google.page("Page")), start)

    def test_totals_are_right_and_do_not_count_the_total_row(self):
        rows = [["Van", "Week", "Miles"]] + [[["Red", "Blue"][i % 2], i, 100 + i] for i in range(8)] + [["Total", "", 828]]
        s = self.make(rows=rows, answers=[spec(columns=[col("Miles", "measure")], summary=[{"label": "Miles", "how": "sum", "column": "Miles", "value": ""}])] * 2)
        s.design("Page", "nice", "redesign")
        p = edits.Page(self.google.page("Page"))
        self.assertIn(828, [x["e"].get("numberValue") for r in p.of("title") for x in p.rows[r]])
        s.take_back("Page")
        s.sheet.work_out = lambda *_: 1656
        with self.assertRaisesRegex(studio.NotHere, "the total 'Miles' is wrong"):
            s.design("Page", "nice", "redesign")

    def test_what_was_asked_beats_neatness_and_the_reply_is_true(self):
        rows = [["Term", "Coach", "Team", "Hours"]] + [[["Spring", "Fall"][i // 5], ["Ann", "Bob"][i % 2], f"Team {i}", i + 1] for i in range(10)] + [["Total", "", "", 55]]
        s = self.make(rows=rows, answers=[spec(group_by=["Term", "Coach"], reply="Each term is now a heading.")])
        start = everything(self.google.page("Page"))
        done = s.design("Page", "the term is there again and again", "structure")
        p, _ = self.shape()
        self.assertEqual([p.rows[r][0]["t"] for r in p.of("group")], ["Spring", "Fall"])
        self.assertEqual(p.rows[p.of("total")[0]][0]["t"], "Total")
        self.assertTrue(self.google.page("Page")["data"][0]["columnMetadata"][p.column("Term")]["hiddenByUser"])
        self.assertEqual(done["reply"], "Each term is now a heading.")
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(everything(self.google.page("Page")), start)
        for r in rows[2:9]:
            r[0] = ""           # hardly any entry has a term: it cannot be a heading
        s = self.make(rows=rows, answers=[spec(group_by=["Term", "Coach"], asked_for=["group_by"], reply="Each term is now a heading.")])
        start = everything(self.google.page("Page"))
        with self.assertRaisesRegex(studio.NotHere, "headings by Term"):
            s.design("Page", "the term is there again and again", "structure")
        self.assertEqual(everything(self.google.page("Page")), start)

    def camp(self, gaps=False):
        """A day in order, with breaks that belong to no block, and a day that is the same everywhere."""
        rows = [["Camp day"], ["What", "Day", "From", "Who", "Till", "Block", "Leader"]]
        for i, (what, block, leader) in enumerate([("Arrival", "", ""), ("Knots", "Skills", "Ada"), ("Maps", "Skills", "Ada"), ("Snack", "", ""), ("Canoe", "Water", ""),
                                                   ("Swim", "Water", ""), ("Lunch", "", ""), ("Songs", "Fire", "Bo"), ("Stories", "Fire", "Bo"), ("Home", "", "")]):
            if gaps and what in ("Snack", "Canoe", "Lunch"):
                rows.append([])
            rows.append([what, "Friday", f"{8 + i:02d}:00", f"Helper {i}", f"{9 + i:02d}:00", block, leader])
        return rows

    def test_breaks_stay_between_the_groups_in_a_day_that_has_an_order(self):
        reading = ["From", "Till", "What", "Who", "Leader", "Block", "Day"]
        for gaps in (False, True):
            s = self.make(rows=self.camp(gaps), answers=[spec(columns=[col("What", "label", 3)], group_by=["Block"], column_order=reading, asked_for=["group_by", "column_order"])])
            start = everything(self.google.page("Page"))
            s.design("Page", "show each block once and the times first", "structure")
            p, kinds = self.shape()
            self.assertEqual([p.rows[r][0]["t"] for r in p.of("group")], ["Skills   ·   Leader: Ada", "Water", "Fire   ·   Leader: Bo"])
            c = p.column("What")
            self.assertEqual([p.cell(r, c)["t"] for r in p.of("data")], ["Arrival", "Knots", "Maps", "Snack", "Canoe", "Swim", "Lunch", "Songs", "Stories", "Home"])
            self.assertEqual(p.names()[:4], ["From", "Till", "What", "Who"])
            self.assertEqual((p.rows[0][0]["t"], p.rows[1][0]["t"]), ("Camp day", "Day: Friday"))       # out of the list, but still said
            self.assertNotIn("blank", kinds[p.head:])
            self.assertTrue(s.take_back("Page"))
            self.assertEqual(everything(self.google.page("Page")), start)

    def test_a_hidden_column_does_not_lock_the_page(self):
        reading = ["From", "Till", "What", "Who", "Block", "Leader", "Day"]
        s = self.make(rows=[[r[1], r[0], *r[2:]] if len(r) > 1 else r for r in self.camp()], answers=[spec(column_order=reading, asked_for=["column_order"], reply="Times first.")])
        self.google.page("Page")
        self.google.call("POST", ":batchUpdate", json={"requests": [{"updateDimensionProperties": {"range": {"sheetId": self.google.page("Page")["properties"]["sheetId"],
                         "dimension": "COLUMNS", "startIndex": 0, "endIndex": 1}, "properties": {"hiddenByUser": True}, "fields": "hiddenByUser"}}]})
        self.assertEqual(s.design("Page", "start and end belong together, time first", "structure")["reply"], "Times first.")
        p, _ = self.shape()
        self.assertEqual((p.names()[:3], p.names()[-1], p.rows[0][0]["t"]), (["From", "Till", "What"], "Day", "Camp day"))

    def test_nothing_easier_is_passed_off_as_the_answer(self):
        rows = [r + [""] for r in PETS]
        s = self.make(rows=rows, answers=[spec(column_order=["Visit", "Pet", "Owner", "Kind", "Vet"], asked_for=["column_order"])] * 2)
        start = everything(self.google.page("Page"))
        with self.assertRaisesRegex(studio.NotHere, "order of the columns"):
            s.design("Page", "put the visit first", "visual")
        self.assertEqual(everything(self.google.page("Page")), start)

    def test_totals_on_top_stay_in_place_when_columns_move(self):
        names = PARTS[0]
        s = self.make(answers=[PARTS_SPEC, spec(column_order=["Status", *[n for n in names if n != "Status"]], asked_for=["column_order"])])
        s.design("Page", "make this easy to use", "redesign")
        p, _ = self.shape()
        above, now = [[x["t"] for x in p.rows[r][:4]] for r in range(p.head)], everything(self.google.page("Page"))
        s.design("Page", "the status should come first", "structure")
        q, _ = self.shape()
        self.assertEqual(q.names()[0], "Status")
        self.assertEqual([[x["t"] for x in q.rows[r][:4]] for r in range(q.head)], above)
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(everything(self.google.page("Page")), now)

    def test_larger_letters_are_clearly_larger(self):
        s = self.make(answers=[spec(letters="large")])
        s.design("Page", "too small for me", "visual")
        cell = self.google.page("Page")["data"][0]["rowData"][2]["values"][1]
        self.assertEqual(cell["userEnteredFormat"]["textFormat"]["fontSize"], 14)

    def test_undo_restores_everything(self):
        s = self.make()
        before = everything(self.google.page("Page"))
        s.design("Page", "make it nice", "redesign")
        self.assertNotEqual(everything(self.google.page("Page")), before)
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(everything(self.google.page("Page")), before)
        self.assertFalse(s.take_back("Page"))

    def test_undo_is_refused_after_someone_typed(self):
        s = self.make()
        s.design("Page", "make it nice", "redesign")
        self.google.typed(self.google.cells(1, 12)[1], {"stringValue": "new"})
        self.assertFalse(s.take_back("Page"))

    def test_level_is_a_ceiling(self):
        for level in ("targeted", "visual"):
            s = self.make()
            before = [[x["t"] for x in r] for r in edits.Page(self.google.page("Page")).rows]
            s.design("Page", "easier to read", level)
            after = self.google.page("Page")
            self.assertEqual([[x["t"] for x in r] for r in edits.Page(after).rows], before)
            self.assertFalse(any(x.get("dataValidation") for r in after["data"][0]["rowData"] for x in r["values"]))
            self.assertFalse(any(m.get("hiddenByUser") for m in after["data"][0]["columnMetadata"]))
        s = self.make()
        s.design("Page", "group it", "structure")
        after = self.google.page("Page")
        self.assertFalse(any(x.get("dataValidation") for r in after["data"][0]["rowData"] for x in r["values"]))
        self.assertEqual(edits.Page(after).head, 0)     # no title either

    def test_damage_is_put_back(self):
        s = self.make()
        before = everything(self.google.page("Page"))
        self.google.harm = lambda g: g.tabs[2]["data"][0]["rowData"][1]["values"][0].update(formattedValue="changed") if 2 in g.tabs else \
            g.tabs[1]["data"][0]["rowData"][8]["values"][1].update(userEnteredFormat={"textFormat": {"strikethrough": True}}, userEnteredValue={"stringValue": "x"})
        with self.assertRaisesRegex(studio.NotHere, "taken back"):
            s.design("Page", "nice", "redesign")
        self.assertEqual(len(self.google.sent), 2)
        self.assertEqual(everything(self.google.page("Page"))[1:], before[1:])

    def test_a_page_that_uses_this_one_must_not_change(self):
        s = self.make(more={"Sums": [["Total"], [5]]}, formulas={"Sums": [["Total"], ["=SUM(Page!E:E)"]]})
        self.google.harm = lambda g: g.cells(2, 1)[0].update(formattedValue="6")
        with self.assertRaisesRegex(studio.NotHere, "another page"):
            s.design("Page", "nice", "redesign")

    def test_positions_that_formulas_count_on_stay(self):
        s = self.make(formulas={"Other": [["=VLOOKUP(A1,Page!A:H,5,FALSE)"]]}, more={"Other": [["x"]]})
        before = edits.Page(self.google.page("Page")).names()
        s.design("Page", "nice", "redesign")
        self.assertEqual(edits.Page(self.google.page("Page")).names(), before)
        s = self.make(formulas={"Other": [["=Page!B4"]]}, more={"Other": [["x"]]})
        s.design("Page", "nice", "redesign")
        self.assertNotIn("group", self.shape()[1])

    def test_no_review_without_a_problem_and_a_review_cannot_widen(self):
        s = self.make(answers=[PARTS_SPEC, {"fine": False, "choice": 0, "steps": [{"op": "dropdown", "args": "{}"}]}])
        s.always_review = True
        s.design("Page", "nice", "visual")
        self.assertEqual([c[0] for c in self.calls], ["design", "review"])
        self.assertIn("only make things readable", s.trace["review_refused"])
        self.assertEqual(len(self.google.sent), 1)
        s = self.make(answers=[PARTS_SPEC, {"fine": False, "choice": 0, "steps": [{"op": "style", "args": '{"rows":"data","size":12}'}]}])
        s.always_review = True
        before = everything(self.google.page("Page"))
        s.design("Page", "nice", "redesign")
        self.assertEqual(len(self.google.sent), 2)
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(everything(self.google.page("Page")), before)

    def test_approved_and_handmade_choices_stand(self):
        s = self.make(rows=PETS, answers=[spec(group_by=["Vet"]), spec(group_by=["Kind"]), spec(group_by=["Kind"])])
        s.design("Page", "group it", "structure")
        self.assertEqual(s.approve("Page", [{"what": "group", "keep": True, "words": "I like how it is grouped"}], "Yes, I like how it is grouped!"), ["group"])
        self.assertEqual(s.approve("Page", [{"what": "order", "keep": True, "words": "never said this"}], "thanks"), [])
        groups = [x for x in self.shape()[0].rows if x[0]["bold"]]
        # by hand: a wider column and another color for the labels
        self.google.tabs[1]["data"][0]["columnMetadata"][1]["pixelSize"] = 333
        s.design("Page", "a bit nicer", "visual")
        self.assertEqual(self.google.tabs[1]["data"][0]["columnMetadata"][1]["pixelSize"], 333)
        self.assertIn("width set by hand", self.calls[-1][1])
        self.assertIn("approved by the person", self.calls[-1][1])
        self.assertEqual(len([x for x in self.shape()[0].rows if x[0]["bold"]]), len(groups))

    def test_grouping_can_be_changed_on_request(self):
        s = self.make(rows=PETS, answers=[spec(group_by=["Vet"]), spec(group_by=["Kind"])])
        before, start = entries(self.google.page("Page")), everything(self.google.page("Page"))
        s.design("Page", "group it", "structure")
        s.design("Page", "group by kind instead", "structure", [{"what": "group", "keep": False, "words": "group by kind instead"}])
        p, kinds = self.shape()
        self.assertEqual(kinds.count("group"), 2)
        self.assertEqual(entries(self.google.page("Page")), before)
        self.assertTrue(s.take_back("Page"))
        self.assertEqual(sorted(p2["t"] for r in edits.Page(self.google.page("Page")).rows for p2 in r[:1] if p2["t"].startswith("Pet ")),
                         sorted(r[0] for r in PETS[1:]))
        self.assertTrue(start)

    def test_running_twice_changes_nothing_more(self):
        s = self.make(answers=[PARTS_SPEC, PARTS_SPEC])
        s.design("Page", "nice", "visual")
        s.design("Page", "nice", "visual")
        self.assertEqual(len(self.google.sent), 1)

    def test_personal_values_are_not_sent(self):
        s = self.make(rows=[["Client", "Phone", "Stage"]] + [[f"Zed {i}", f"555-010{i}", ["new", "won"][i % 2]] for i in range(6)], answers=[spec()])
        s.design("Page", "nice", "redesign")
        self.assertNotIn("Zed", self.calls[0][1])
        self.assertNotIn("555-", self.calls[0][1])
        saved = "".join(p.read_text() for p in s.states.folder.glob("*.json"))
        self.assertNotIn("Zed", saved)

    def test_unclear_pages_go_to_the_full_agent(self):
        s = self.make(rows=[["just a note"], ["another line"]])
        with self.assertRaises(studio.NotHere):
            s.design("Page", "nice", "redesign")
        self.assertEqual(self.calls, [])

    def test_many_random_layouts_keep_entries_and_can_be_undone(self):
        rnd, tried = random.Random(7), 0
        for n in range(60):
            cols, rows = rnd.randint(3, 8), rnd.randint(3, 25)
            table = [[f"Field {c}" for c in range(cols)]] + [
                [rnd.choice([f"v{rnd.randint(0, 3 + c * 4)}", rnd.randint(0, 99), "" if c else "x"]) if c else f"item {r % (rows - 1)}" for c in range(cols)] for r in range(rows)]
            wish = spec(group_by=[f"Field {rnd.randrange(cols)}"], order_by=[{"column": f"Field {rnd.randrange(cols)}", "descending": rnd.random() < .5}],
                        columns=[col(f"Field {c}", rnd.choice(["label", "category", "status", "note", "measure"]), rnd.randint(1, 3), v1="good", v2="bad") for c in range(cols)],
                        summary=[{"label": "All", "how": "count", "column": "Field 0", "value": ""}])
            if n % 3 == 0:
                table.append(["Total"] + [""] * (cols - 2) + [5])
            g = Google({"Page": table})
            raw = g.page("Page")
            facts = analyze.analyze(raw)
            settled = layout.settle(wish, facts)
            level = rnd.choice(list(layout.LEVELS))
            good, _ = layout.rank(facts, settled, edits.Page(raw), level, {})
            for _, _, cand in rnd.sample(good, min(4, len(good))):
                g = Google({"Page": table})
                raw = g.page("Page")
                start, held = everything(raw), entries(raw)
                try:
                    d = layout.compose(raw, facts, settled, cand, level, {})
                except edits.EditError:
                    continue
                if not d.requests:
                    continue
                tried += 1
                g.call("POST", json={"requests": d.requests})
                self.assertEqual(layout.problems(d, g.page("Page")), [], (n, cand))
                self.assertEqual(entries(g.page("Page")), held, (n, cand))
                g.call("POST", json={"requests": d.undo})
                self.assertEqual(everything(g.page("Page")), start, (n, level, cand))
        self.assertGreater(tried, 100)


class LayoutTest(unittest.TestCase):
    def test_colors_can_be_read(self):
        from design import INK, MUTED, THEMES, TONES
        for back, ink in TONES.values():
            self.assertGreaterEqual(layout.contrast(back, ink), 4.5)
        for accent, tint in THEMES.values():
            self.assertGreaterEqual(layout.contrast(accent, "#FFFFFF"), 4.5)
            self.assertGreaterEqual(layout.contrast(tint, INK), 4.5)
        self.assertGreaterEqual(layout.contrast("#FFFFFF", MUTED), 4.5)

    def test_state_survives_renaming_and_rejects_damage(self):
        with tempfile.TemporaryDirectory() as d:
            store = state.States(Path(d), "BOOK")
            store.path(1).write_text("{broken")
            s = store.load(1)
            self.assertEqual(s["layout"], {})
            facts = analyze.analyze(Google({"Page": PETS}).page("Page"))
            s["seen"] = state.seen({**facts, "look": None})
            s["layout"] = {"group": "Vet", "order": ["Pet", "Vet"], "headings": []}
            s["approved"] = [{"what": "group", "value": "Vet", "words": "good"}]
            renamed = [["Pet", "Owner", "Kind", "Visit", "Doctor"]] + PETS[1:]
            notes = state.reconcile(s, {**analyze.analyze(Google({"Page": renamed}).page("Page")), "look": None})
            self.assertIn("Vet is now called Doctor", notes)
            self.assertEqual(s["approved"][0]["value"], "Doctor")


if __name__ == "__main__":
    unittest.main()
