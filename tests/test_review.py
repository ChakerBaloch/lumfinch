import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import review  # noqa: E402


def grid(rows, widths=None, **sheet):
    """Cells are plain values; a string starting with '=' is a formula shown as 1, or as its error."""
    def cell(v, head):
        if v in (None, ""):
            return {}
        f = {"textFormat": {"bold": head, "fontSize": 10}}
        if isinstance(v, str) and v.startswith("="):
            bad = "#REF!" in v
            return {"userEnteredValue": {"formulaValue": v}, "formattedValue": "#REF!" if bad else "1", "effectiveFormat": f,
                    "effectiveValue": {"errorValue": {"type": "REF"}} if bad else {"numberValue": 1}}
        value = {"stringValue": v} if isinstance(v, str) else {"numberValue": v}
        return {"userEnteredValue": value, "effectiveValue": value, "formattedValue": str(v), "effectiveFormat": f}
    data = {"rowData": [{"values": [cell(v, i == 0) for v in r]} for i, r in enumerate(rows)],
            "columnMetadata": [{"pixelSize": w} for w in widths or [300] * max(map(len, rows))]}
    return review.Grid({"properties": {}, "data": [data], **sheet})


def problems(*a, **kw):
    return " | ".join(f"{f['where']}: {f['problem']}" for f in review.audit(grid(*a, **kw)))


class ReviewTest(unittest.TestCase):
    def test_clean_table_passes(self):
        self.assertEqual(problems([["Name", "Cost"], ["Ann", 3], ["Bo", 5], ["Cy", 8]]), "")

    def test_redundancy_is_found(self):
        rows = [["Date", "", "Session", "Chair", "Topic"]]
        rows += [["Jan 30", "", f"S{i // 3}", f"Chair {i // 3}", f"Topic {i}"] for i in range(9)]
        text = problems(rows)
        self.assertIn("every row repeats 'Jan 30'", text)
        self.assertIn("column B: empty spacer column", text)
        self.assertIn("Chair never varies within Session", text)

    def test_wrong_things_are_found(self):
        rows = [["Name", "Status", "Amount", "Calc"]]
        rows += [[f"N{i}", "🟢 OK", "1,200", f"=C{i + 2}*2"] for i in range(6)]
        rows[3][3] = "=C9*2"
        rows.append(["N9", "🟢 OK", "5", "=#REF!"])
        text = problems(rows)
        for expected in ("1 formula error", "D4, D8: formula differs", "emoji used as status", "stored as text", "type this by hand"):
            self.assertIn(expected, text)

    def test_repeated_header_and_cut_off_text(self):
        rows = [["Topic", "Who", "Role"], ["A very long topic name that cannot fit", "Ann", "Lead"],
                ["Topic", "Who", "Role"], ["B", "Bo", "Lead"]]
        text = problems(rows, widths=[90, 100, 100])
        self.assertIn("header row is repeated 1", text)
        self.assertIn("cut off", text)

    def test_formula_shape(self):
        self.assertEqual(review.shape("=B2*$C$1", 1, 3), review.shape("=B9*$C$1", 8, 3))
        self.assertNotEqual(review.shape("=B2*2", 1, 3), review.shape("=B3*2", 1, 3))

    def test_copied_rows_and_buried_rates(self):
        rows = [["Name", "City", "Net", "Gross"]] + [[f"N{i}", "Rome", i, f"=C{i + 2}*1.07"] for i in range(5)]
        self.assertIn("a rate is typed inside the formula", problems(rows))
        rows = [["Name", "City", "Net"], ["A", "Rome", 1], ["B", "Oslo", 2], ["A", "Rome", 1]]
        self.assertIn("1 row(s) are exact copies", problems(rows))
