import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import edits  # noqa: E402
import fixture  # noqa: E402
import program  # noqa: E402

ROWS = [["Start", "End", "What", "Cost"], ["**Morning"], ["t:9:00 AM", "t:9:30 AM", "Talk A", 10], ["t:9:30 AM", "t:9:45 AM", "Break", 5],
        ["t:9:45 AM", "t:10:15 AM", "Talk B", 20], ["**Afternoon"], ["t:1:00 PM", "t:1:30 PM", "Talk C", 30]]
RAW = {**fixture.grid(ROWS).sheet, "properties": {"title": "Plan", "sheetId": 1, "gridProperties": {"rowCount": 30, "columnCount": 4}}}


def after(code, allow=(), columns=()):
    out = program.run(RAW, code)
    return [[x["t"] for x in r] for r in program.permitted(out["steps"], allow, columns, RAW).page.rows]


class ProgramTest(unittest.TestCase):
    def test_nothing_outside_the_library_can_be_reached(self):
        for code in ("import os", "page._data", "().__class__", "'{0}'.format(page)", "(x for x in [1]).gi_frame", "lambda: 0 .__code__",
                     "f'{page._edit}'", "class A: pass", "with page: pass", "try:\n x=1\nexcept: pass", "__builtins__", "page.rows = []",
                     "open('/auth/auth.json')", "eval('1')", "getattr(page, '_data')", "print.__self__", "def _f(): pass", "2 ** 9",
                     "[].sort.__self__", "global x", "del page", "'a'.encode()", "page.entries[0].kind.join.__self__"):
            with self.assertRaises(program.ProgramError, msg=code):
                program.run(RAW, code)

    def test_runaway_programs_are_stopped(self):
        with self.assertRaisesRegex(program.ProgramError, "too long|too much"):
            program.run(RAW, "x = [0] * (10 * 1000 * 1000 * 1000)")
        with self.assertRaisesRegex(program.ProgramError, "too many"):
            program.run(RAW, "for i in range(5000): page.entries[0].insert_above()")

    def test_changes_beyond_what_was_allowed_are_refused(self):
        for code, allow in (("page.entries[0].delete()", ["blank_rows"]), ("page.entries[0]['What'] = 'x'", ["looks"]),
                            ("page.entries[0]['Cost'] = 1", ["values"]), ("page.do('sort', by='Cost')", ["values"]),
                            ("page.entries[0].formula('Cost', '=IMPORTXML(\"http://x\",\"y\")')", ["formulas"]),
                            ("page.do('replace_text', find='Talk', replace='x')", ["values"])):
            with self.assertRaises(edits.EditError, msg=code):
                after(code, allow, ["What"] if "replace" not in code else ["Start"])

    def test_a_new_name_does_not_lift_the_limits_of_a_column(self):
        rename = "page.do('rename_column', column='Cost', name='Price')\n"
        for code in (rename + "page.entries[0]['Price'] = 1", rename + "page.do('set_values', rows='data', column='Price', value=1)"):
            with self.assertRaises(edits.EditError, msg=code):
                after(code, ["columns"])
            with self.assertRaises(edits.EditError, msg=code):
                after(code, ["columns", "values"], ["What"])
            self.assertEqual(after(code, ["columns", "values"], ["Cost"])[2][3], "1")
        self.assertEqual(after("page.do('add_column', name='Paid')\npage.entries[0]['Paid'] = 'Yes'", ["columns"])[2][4], "Yes")

    def test_a_plus_sign_does_not_make_a_formula(self):
        out = program.run(RAW, "page.entries[0]['What'] = '+IMPORTDATA(A2)'")
        sent = program.permitted(out["steps"], ["values"], ["What"], RAW).requests
        self.assertEqual(sent[0]["updateCells"]["rows"][0]["values"][0]["userEnteredValue"], {"stringValue": "+IMPORTDATA(A2)"})

    def test_every_way_of_replacing_is_counted(self):
        for code in ("page.do('set_values', rows='data', column='What', value='x')", "page.do('replace_text', find='a', replace='o', columns=['What'])"):
            self.assertGreater(program.overwritten(program.run(RAW, code)["steps"], RAW), 2, code)
        self.assertEqual(program.overwritten(program.run(RAW, "page.do('style', rows='data', bold=True)")["steps"], RAW), 0)

    def test_times_rows_and_new_entries(self):
        rows = after("""
late = [r for r in page.entries if r.minutes("Start") >= 585]
b = next(r for r in page.entries if r.has("break"))
b["End"] = clock(b.minutes("End") + 10)
for r in late:
    if r.heading["Start"] == "Morning":
        r["Start"], r["End"] = clock(r.minutes("Start") + 10), clock(r.minutes("End") + 10)
new = late[-1].add_above({"Start": "12:00 PM", "End": "1:00 PM", "What": "Lunch"})
check(new.below["What"] == "Talk C", "lunch comes first")
""", ["values", "new_entries"], ["Start", "End"])
        self.assertEqual([r[:3] for r in rows[3:5]], [["9:30 AM", "9:55 AM", "Break"], ["9:55 AM", "10:25 AM", "Talk B"]])
        self.assertEqual(rows[6][:3], ["12:00 PM", "1:00 PM", "Lunch"])

    def test_stored_time_numbers_are_typed_as_times(self):
        rows = after("page.entries[0]['End'] = 0.40625\npage.entries[0].add_below({'Start': 0.40625, 'What': 'Buffer', 'Cost': 0.5})", ["values", "new_entries"], ["End"])
        self.assertEqual((rows[2][1], rows[3][:4]), ("9:45 AM", ["9:45 AM", "", "Buffer", "0.5"]))
        with self.assertRaisesRegex(program.ProgramError, "not a time"):
            after("page.entries[0]['End'] = 945", ["values"], ["End"])

    def test_moving_and_answering(self):
        rows = after("b = next(r for r in page.entries if r.has('break'))\nb.move_below(page.entries[-1])", ["order"])
        self.assertEqual([r[2] if len(r) > 2 else r[0] for r in rows[1:]], ["Morning", "Talk A", "Talk B", "Afternoon", "Talk C", "Break"])
        self.assertEqual(program.run(RAW, "answer(f'{sum(r.number_in(\"Cost\") for r in page.entries)}')")["answer"], "65")

    def test_a_heading_gives_its_text_for_any_column(self):
        self.assertEqual(program.run(RAW, "answer(page.entries[-1].heading['What'])")["answer"], "Afternoon")

    def test_sorting_must_put_the_wanted_value_first(self):
        after("page.do('sort', by=['What'], first='Break')", ["order"])
        with self.assertRaisesRegex(program.ProgramError, "would not put Talk B first"):
            after("page.do('sort', by=['What'], first='Talk B')", ["order"])

    def test_errors_say_where(self):
        with self.assertRaisesRegex(program.ProgramError, r"line 2: .*no column 'Price'"):
            program.run(RAW, "x = 1\npage.entries[0]['Price']")
        with self.assertRaisesRegex(program.ProgramError, "check at the end failed: wrong"):
            program.run(RAW, "page.entries[0].insert_above()\ncheck(False, 'wrong')")
        with self.assertRaisesRegex(program.ProgramError, "changed nothing"):
            program.run(RAW, "x = 1")

    def test_summary_counts_what_was_done(self):
        out = program.run(RAW, "for r in page.entries:\n    r.insert_below()\n    r['What'] = 'x'")
        edit = program.permitted(out["steps"], ["blank_rows", "values"], ["What"], RAW)
        self.assertEqual(program.summary(out["steps"], edit.facts), ["added 4 blank rows", "filled in or changed What in 4 rows"])
        self.assertEqual(program.overwritten(out["steps"], RAW), 4)


if __name__ == "__main__":
    unittest.main()
