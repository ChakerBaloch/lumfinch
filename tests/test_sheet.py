import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import sheet  # noqa: E402


class Session:
    """Answers like the Sheets API for one tab whose cells hold `existing`."""
    def __init__(self, existing=(), full="Data!A1:Z1000", status=200):
        self.existing, self.full, self.status, self.calls = list(existing), full, status, []

    def request(self, method, url, **kw):
        self.calls.append((method, unquote(url), kw))
        body = {"range": self.full, "values": self.existing}
        if self.status >= 400:
            body = {"error": {"message": "The caller does not have permission"}}
        return type("R", (), {"status_code": self.status, "json": lambda _: body})()

    def methods(self):
        return [c[0] for c in self.calls]


class BusyTest(unittest.TestCase):
    def test_waits_when_google_is_busy_but_never_repeats_a_change_that_may_have_worked(self):
        def answers(*codes):
            session = mock.Mock()
            session.request.side_effect = [mock.Mock(status_code=c, json=lambda: {"ok": 1}) for c in codes]
            return sheet.Sheet(session, "ID")
        with mock.patch.object(sheet.time, "sleep") as sleep:
            self.assertEqual(answers(429, 429, 200).call("POST", ":batchUpdate"), {"ok": 1})
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual(answers(503, 200).call("GET"), {"ok": 1})
            with self.assertRaises(sheet.SheetError):
                answers(503, 200).call("POST", ":batchUpdate")
            for code, refused in ((400, True), (503, False)):       # after a 503 the change may have been made
                with self.assertRaises(sheet.SheetError) as e:
                    answers(code).call("POST", ":batchUpdate")
                self.assertEqual(e.exception.refused, refused)


class SheetTest(unittest.TestCase):
    def test_the_installed_command_works_through_its_link(self):
        with tempfile.TemporaryDirectory() as d:
            link, page = Path(d) / "sheet", Path(d) / "page.json"
            link.symlink_to(Path(sheet.__file__).resolve())
            page.write_text(json.dumps({"title": "T", "tabs": {"Plan": [["Name", "Paid"], ["Ana", 5]]}}))
            env = {**os.environ, "SHEET_FIXTURE": str(page)}
            for args, text in ((["edit", "--help"], "space_groups"), (["info"], "Plan"), (["profile", "Plan"], "Paid")):
                r = subprocess.run([sys.executable, str(link), *args], capture_output=True, text=True, env=env)
                self.assertEqual((r.returncode, text in r.stdout), (0, True), r.stderr[-300:])

    def test_write_covers_exactly_the_rows(self):
        s = Session(full="'My Tab'!Y5:Z1000")
        sheet.Sheet(s, "ID").write("My Tab!Y5", [[1], [1, 2, 3]])
        method, url, kw = s.calls[-1]
        self.assertEqual(method, "PUT")
        self.assertTrue(url.endswith("/ID/values/'My Tab'!Y5:AA6"), url)
        self.assertEqual(kw["json"], {"values": [[1], [1, 2, 3]]})

    def test_existing_data_needs_overwrite(self):
        s = Session([["old"]])
        with self.assertRaisesRegex(sheet.SheetError, "already has data.*old"):
            sheet.Sheet(s, "ID").write("Data!A1", [["new"]])
        self.assertNotIn("PUT", s.methods())
        result = sheet.Sheet(s, "ID").write("Data!A1", [["new"]], overwrite=True)
        self.assertEqual(result["replaced"], [["old"]])
        self.assertIn("PUT", s.methods())

    def test_google_errors_are_readable(self):
        with self.assertRaisesRegex(sheet.SheetError, "403: The caller"):
            sheet.Sheet(Session(status=403), "ID").read("Data")

    def test_bad_rows_are_rejected(self):
        for text in ("nope", "[]", "[[]]", '["a"]', '{"a": 1}'):
            with self.assertRaises(sheet.SheetError):
                sheet.read_rows(io.StringIO(text))

    def test_build_refuses_an_existing_tab_then_backs_it_up(self):
        spec = {"tabs": [{"tab": "data", "blocks": [{"type": "title", "text": "Hi"}]}]}
        found = {"sheets": [{"properties": {"title": "Data", "sheetId": 7, "gridProperties": {"rowCount": 9, "columnCount": 3}},
                             "conditionalFormats": [{}, {}], "charts": [{"chartId": 5}],
                             "data": [{}]}]}
        s = sheet.Sheet(None, "ID")
        sent = []
        s.call = lambda method, path="", **kw: sent.append(kw["json"]["requests"]) if method == "POST" else found
        with self.assertRaisesRegex(sheet.SheetError, "already exist"):
            s.build(json.loads(json.dumps(spec)))
        self.assertEqual(s.build(json.loads(json.dumps(spec)), dry_run=True)["would_replace"], ["data"])
        self.assertEqual(sent, [])
        out = s.build(json.loads(json.dumps(spec)), replace=True)
        kinds = [k for r in sent[0] for k in r]
        self.assertEqual(kinds[0], "duplicateSheet")
        self.assertEqual(kinds.count("deleteConditionalFormatRule"), 2)
        self.assertNotIn("deleteSheet", kinds)
        self.assertIn("backup", out["backups"][0])

    def test_raw_requests_that_touch_contents_need_permission(self):
        s = sheet.Sheet(None, "ID")
        s.call = lambda *a, **kw: self.fail("must not be sent")
        for r in ({"deleteSheet": {}}, {"repeatCell": {"fields": "*"}}):
            with self.assertRaisesRegex(sheet.SheetError, "allow-risky"):
                s.batch([r])

    def test_making_a_page_smaller_needs_permission(self):
        s, sent = sheet.Sheet(None, "ID"), []
        s.info = lambda: {"tabs": [{"tab": "A", "sheetId": 0, "rowCount": 100, "columnCount": 5}]}
        s.contents = lambda: []
        s.call = lambda *a, **kw: sent.append(kw["json"])

        def resize(fields, **size):
            return [{"updateSheetProperties": {"properties": {"sheetId": 0, "gridProperties": size}, "fields": fields}}]
        for r in (resize("gridProperties.rowCount", rowCount=1), resize("gridProperties(frozenRowCount,columnCount)", columnCount=4),
                  resize("gridProperties", frozenRowCount=1), resize("*", rowCount=100)):
            with self.assertRaisesRegex(sheet.SheetError, "allow-risky"):
                s.batch(r)
        self.assertEqual(sent, [])
        s.batch(resize("gridProperties.rowCount", rowCount=200))
        s.batch(resize("gridProperties.frozenRowCount", frozenRowCount=1))
        self.assertEqual(len(sent), 2)

    def test_formula_trials_always_clean_up(self):
        s, sent = sheet.Sheet(None, "ID"), []

        def call(method, path="", **kw):
            sent.append(kw.get("json"))
            if method == "PUT":
                raise sheet.SheetError("boom")
        s.call = call
        with self.assertRaises(sheet.SheetError):
            s.try_formulas(["=1"])
        self.assertEqual(sent[0]["requests"][0]["addSheet"]["properties"]["sheetId"],
                         sent[-1]["requests"][0]["deleteSheet"]["sheetId"])
