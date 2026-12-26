import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import design  # noqa: E402

EXAMPLES = sorted((ROOT / "skills/design-sheet/examples").glob("*.json"))


def compile_(spec):
    refs = design.plan(spec)
    ids = {t["tab"]: 100 + i for i, t in enumerate(spec["tabs"])}
    return refs, design.compile_design(spec, refs, ids)


def page(*blocks, **tab):
    return {"tabs": [{"tab": "It's", "blocks": list(blocks), **tab}]}


def table(**kw):
    return {"type": "table", "name": "t", "columns": [{"name": "Item"}, {"name": "Cost", "type": "currency"}],
            "rows": [["a", 1], ["b", 2]], **kw}


def cell(requests, row, col):
    rows = next(r["updateCells"]["rows"] for r in requests if "updateCells" in r)
    return rows[row]["values"][col]


class DesignTest(unittest.TestCase):
    def test_examples_compile_inside_their_grid(self):
        self.assertTrue(EXAMPLES)
        for path in EXAMPLES:
            spec = json.loads(path.read_text())
            _, requests = compile_(spec)
            sizes = {100 + i: (t["_rows"], len(t["_widths"])) for i, t in enumerate(spec["tabs"])}

            def walk(x):
                if isinstance(x, dict):
                    if "endRowIndex" in x:
                        rows, cols = sizes[x["sheetId"]]
                        self.assertTrue(0 <= x["startRowIndex"] < x["endRowIndex"] <= rows, x)
                        self.assertTrue(0 <= x["startColumnIndex"] < x["endColumnIndex"] <= cols, x)
                    for v in x.values():
                        walk(v)
                elif isinstance(x, list):
                    for v in x:
                        walk(v)
                elif isinstance(x, str):
                    self.assertIsNone(design.REF.search(x), x)
            walk(requests)
            for r in requests:
                self.assertEqual(len(r), 1)
                if "updateCells" in r:
                    u = r["updateCells"]
                    self.assertEqual(len(u["rows"]), u["range"]["endRowIndex"])
                    self.assertEqual({len(x["values"]) for x in u["rows"]}, {u["range"]["endColumnIndex"]})

    def test_names_become_the_right_addresses(self):
        b = table(spare_rows=3, totals={"Cost": "sum"})
        b["columns"].append({"name": "Double", "type": "currency", "formula": "={row.Cost}*2"})
        refs, req = compile_(page({"type": "title", "text": "T"},
                                  {"type": "kpis", "items": [{"label": "All", "value": "=SUM({t.Cost})"}]}, b))
        # title row 1, gap, cards rows 3-4, gap, header row 6, data rows 7-11, total row 12
        self.assertEqual(refs["t"]["Cost"], "'It''s'!$B$7:$B$11")
        self.assertEqual(cell(req, 3, 0)["userEnteredValue"], {"formulaValue": "=SUM('It''s'!$B$7:$B$11)"})
        self.assertEqual(cell(req, 7, 2)["userEnteredValue"], {"formulaValue": "=$B8*2"})
        self.assertEqual(cell(req, 11, 1)["userEnteredValue"], {"formulaValue": "=SUM(B7:B11)"})

    def test_section_titles_are_not_counted_as_entries(self):
        rows = [{"section": "One"}, ["a", 1], {"section": "Two"}, ["b", 2]]
        _, req = compile_(page(table(rows=rows, totals={"Item": "count", "Cost": "count"})))
        self.assertEqual(cell(req, 5, 0)["userEnteredValue"], {"formulaValue": "=COUNTA(A2:A5)-COUNTA(A2,A4)"})
        self.assertEqual(cell(req, 5, 1)["userEnteredValue"], {"formulaValue": "=COUNTA(B2:B5)"})

    def test_array_literals_are_left_alone(self):
        b = table()
        b["columns"].append({"name": "X", "formula": '=SPARKLINE({1,2},{"max",1.5})'})
        _, req = compile_(page(b))
        self.assertIn('{"max",1.5}', cell(req, 1, 2)["userEnteredValue"]["formulaValue"])

    def test_dates_and_times_are_real_values(self):
        self.assertEqual(design.serial("1900-01-01", "date"), 2)
        self.assertAlmostEqual(design.serial("8:15 AM", "time"), 0.34375)
        self.assertAlmostEqual(design.serial("14:30", "time"), 14.5 / 24)
        with self.assertRaises(design.SpecError):
            design.serial("soon", "date")

    def test_mistakes_are_explained(self):
        status = {"name": "S", "type": "status", "options": {"Done": "good"}}
        cases = [
            (page(table(rows=[["a"]])), "needs 2 values"),
            (page(table(rows=[["a", "lots"]])), "text in a currency column"),
            (page(table(columns=[status], rows=[["Dnoe"]])), "not an option"),
            (page(table(colums=[])), "unknown field"),
            (page({"type": "kpis", "items": [{"label": "x", "value": "=SUM({nope.Cost})"}]}), "named 'nope'"),
            (page(table(), {"type": "charts", "items": [{"kind": "bar", "title": "c", "table": "t", "x": "Item", "y": "Csot"}]}),
             "no column 'Csot'"),
            (page(table(), table()), "already used"),
            (page({"type": "banner"}), "type must be"),
        ]
        for spec, message in cases:
            with self.assertRaisesRegex(design.SpecError, message):
                compile_(copy.deepcopy(spec))

    def test_sections_have_no_filter(self):
        kinds = lambda b: [k for r in compile_(page(b))[1] for k in r]     # noqa: E731
        self.assertIn("setBasicFilter", kinds(table()))
        self.assertNotIn("setBasicFilter", kinds(table(rows=[{"section": "One"}, ["a", 1]])))

    def test_split_covers_every_column_once(self):
        for widths in ([90, 320, 100, 200, 100], [300, 50, 50], [100] * 6, [10, 10, 900]):
            for n in range(1, len(widths) + 1):
                parts = design.split(widths, n)
                self.assertEqual(len(parts), n)
                self.assertEqual([c for a, b in parts for c in range(a, b)], list(range(len(widths))))

    def test_tables_leave_room_for_people(self):
        def grid(*blocks):
            _, req = compile_(page(*blocks))
            return next(r["updateSheetProperties"]["properties"]["gridProperties"] for r in req if "updateSheetProperties" in r), req
        g, req = grid(table())
        self.assertFalse(g["hideGridlines"])
        self.assertEqual(g["columnCount"], 5)
        self.assertNotIn("backgroundColorStyle", cell(req, 1, 0)["userEnteredFormat"])
        self.assertTrue(grid({"type": "title", "text": "T"})[0]["hideGridlines"])

    def test_combo_puts_the_last_measure_on_the_right(self):
        b = table()
        b["columns"].append({"name": "Rate", "type": "percent"})
        b["rows"] = [["a", 1, 0.5], ["b", 2, 0.7]]
        chart = {"kind": "combo", "title": "c", "table": "t", "x": "Item", "y": ["Cost", "Rate"]}
        _, req = compile_(page(b, {"type": "charts", "items": [chart]}))
        series = next(r["addChart"]["chart"]["spec"]["basicChart"]["series"] for r in req if "addChart" in r)
        self.assertEqual([(s["type"], s["targetAxis"]) for s in series], [("COLUMN", "LEFT_AXIS"), ("LINE", "RIGHT_AXIS")])
