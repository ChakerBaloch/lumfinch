#!/usr/bin/env python3
"""Read, design and check the one Google Sheet this sandbox is configured for.

To make something people will use, describe it as a design and run `sheet build`;
`write` only fills in plain values. Guides: /app/skills/*/SKILL.md

Ranges use A1 notation, e.g. "Sheet1!A1:C10" or just "Sheet1" for a whole tab.
Rows are a JSON list of lists on stdin, e.g. [["Name","Total"],["Ali","=SUM(B3:B9)"]]
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design  # noqa: E402
import edits  # noqa: E402
import review  # noqa: E402

API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets"
EXPORT = "https://docs.google.com/spreadsheets/d/{}/export"
TIMEOUT = 60
WAITS = (4, 10, 20, 35)      # seconds; Google counts reads and changes per minute
CHANGED = Path("/tmp/sheet-changed")    # tells the controller that a final look by the model is due
WRITES = ("write", "append", "clear", "add-tab", "build", "batch", "edit")
# Raw requests that can lose or rewrite what is in cells.
RISKY = {"deleteSheet", "deleteRange", "deleteDimension", "cutPaste", "copyPaste", "findReplace", "updateCells",
         "deleteDuplicates", "trimWhitespace", "textToColumns", "pasteData", "autoFill", "sortRange",
         "randomizeRange", "insertRange", "moveDimension", "mergeCells", "deleteTable", "deleteNamedRange"}


class SheetError(Exception):
    pass


class Sheet:
    def __init__(self, session, sheet_id):
        self.session, self.id, self.base = session, sheet_id, f"{API}/{sheet_id}"

    def call(self, method, path="", **kw):
        for wait in (*WAITS, None):
            r = self.session.request(method, self.base + path, timeout=TIMEOUT, **kw)
            # 429 means that Google did nothing yet; after another failure a change may have been made, so only reading is repeated.
            if wait is None or not (r.status_code == 429 or method == "GET" and r.status_code in (500, 502, 503)):
                break
            time.sleep(wait)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code >= 400:
            message = body.get("error", {}).get("message", "unexpected response")
            raise SheetError(f"Google returned {r.status_code}: {message}")
        return body

    def info(self):
        data = self.call("GET", params={"fields": "properties(title,locale,timeZone),sheets.properties"})
        tabs = [{"tab": s["properties"]["title"], "sheetId": s["properties"].get("sheetId"),
                 **({"hidden": True} if s["properties"].get("hidden") else {}),
                 **s["properties"].get("gridProperties", {})} for s in data.get("sheets", [])]
        return {**data["properties"], "tabs": tabs}

    def read(self, rng, formulas=False):
        option = "FORMULA" if formulas else "FORMATTED_VALUE"
        return self.call("GET", f"/values/{quote(rng, safe='')}",
                         params={"valueRenderOption": option}).get("values", [])

    def target(self, rng, rows):
        """The exact cells that rows will cover when written at rng."""
        r = self.call("GET", f"/values/{quote(rng, safe='')}")["range"]
        tab, _, cells = r.rpartition("!")
        start = cells.split(":")[0]
        letters = start.rstrip("0123456789")
        first_row = int(start[len(letters):] or 1)
        col = 0
        for ch in letters:
            col = col * 26 + ord(ch) - 64
        last, name = col + max(map(len, rows)) - 1, ""
        while last:
            last, rem = divmod(last - 1, 26)
            name = chr(65 + rem) + name
        return f"{tab}!{letters}{first_row}:{name}{first_row + len(rows) - 1}"

    def write(self, rng, rows, overwrite=False, raw=False):
        cells = self.target(rng, rows)
        old = self.read(cells, formulas=True)
        if any(c != "" for row in old for c in row) and not overwrite:
            raise SheetError(f"{cells} already has data: {json.dumps(old, ensure_ascii=False)[:500]}\n"
                             "Use --overwrite only if replacing it is part of the goal.")
        r = self.call("PUT", f"/values/{quote(cells, safe='')}",
                      params={"valueInputOption": "RAW" if raw else "USER_ENTERED"},
                      json={"values": rows})
        return {"updated": r.get("updatedRange"), "cells": r.get("updatedCells"), "replaced": old}

    def append(self, rng, rows, raw=False):
        r = self.call("POST", f"/values/{quote(rng, safe='')}:append",
                      params={"valueInputOption": "RAW" if raw else "USER_ENTERED",
                              "insertDataOption": "INSERT_ROWS"}, json={"values": rows})
        return {"updated": r.get("updates", {}).get("updatedRange")}

    def clear(self, rng):
        old = self.read(rng, formulas=True)
        r = self.call("POST", f"/values/{quote(rng, safe='')}:clear", json={})
        return {"cleared": r.get("clearedRange"), "removed": old}

    def add_tab(self, title):
        self.call("POST", ":batchUpdate",
                  json={"requests": [{"addSheet": {"properties": {"title": title}}}]})
        return {"added": title}

    # Design, review and rendering

    def grid(self, tab):
        body = self.call("GET", params={"ranges": design.quoted(tab), "includeGridData": "true",
                                        "fields": review.FIELDS})
        return review.Grid(body["sheets"][0])

    def page(self, tab):
        """Everything about one page, for edits.Page."""
        return self.call("GET", params={"ranges": design.quoted(tab), "includeGridData": "true", "fields": edits.FIELDS})["sheets"][0]

    def contents(self):
        """What every page holds, ignoring empty rows, so that inserting blank rows is no difference."""
        tabs = [t["tab"] for t in self.info()["tabs"]]
        found = self.call("GET", "/values:batchGet", params={"ranges": [design.quoted(t) for t in tabs],
                                                             "valueRenderOption": "UNFORMATTED_VALUE"}).get("valueRanges", [])
        return [[r for r in v.get("values", []) if any(x != "" for x in r)] for v in found]

    def values(self, tab):
        """What a page holds, without how it is shown: 14325 and 14,325 are the same."""
        return self.call("GET", f"/values/{quote(design.quoted(tab), safe='')}", params={"valueRenderOption": "UNFORMATTED_VALUE"}).get("values", [])

    def formulas(self):
        """The formulas of every page except old backups: {page: rows}."""
        tabs = [t["tab"] for t in self.info()["tabs"] if "(backup " not in t["tab"]]
        found = self.call("GET", "/values:batchGet", params={"ranges": [design.quoted(t) for t in tabs], "valueRenderOption": "FORMULA"})
        return {t: v.get("values", []) for t, v in zip(tabs, found.get("valueRanges", []))}

    def batch(self, requests, allow_risky=False, dry_run=False):
        if not (isinstance(requests, list) and requests and all(isinstance(r, dict) and len(r) == 1 for r in requests)):
            raise SheetError("stdin must be a JSON list of requests, each with exactly one request type")
        risky = sorted({k for r in requests for k in r if k in RISKY or
                        (k == "repeatCell" and any(w in str(r[k].get("fields", "*")) for w in ("*", "userEnteredValue")))})
        if risky and not allow_risky:
            raise SheetError(f"{risky} can change or delete cell contents. "
                             "Use --allow-risky only if that is part of the goal.")
        if dry_run:
            return {"requests": len(requests), "risky": risky, "applied": False}
        before = None if risky else self.contents()
        self.call("POST", ":batchUpdate", json={"requests": requests})
        return {"requests": len(requests), "risky": risky, "applied": True,
                **({} if risky else {"contents_unchanged": self.contents() == before})}

    def build(self, spec, replace=False, dry_run=False):
        refs = design.plan(spec)
        found = self.call("GET", params={"fields": "sheets(properties,conditionalFormats.ranges,charts.chartId,"
                          "slicers.slicerId,bandedRanges.bandedRangeId,protectedRanges.protectedRangeId,"
                          "filterViews.filterViewId,basicFilter.range,tables.tableId,merges)"}).get("sheets", [])
        existing = {s["properties"]["title"].lower(): s for s in found}
        taken = {s["properties"]["sheetId"] for s in found}
        clash = [t["tab"] for t in spec["tabs"] if t["tab"].lower() in existing]
        ids, setup, backups = {}, [], []

        def new_id():
            i = random.choice([n for n in (random.randrange(1, 2**31 - 1) for _ in range(9)) if n not in taken])
            taken.add(i)
            return i
        for t in spec["tabs"]:
            old = existing.get(t["tab"].lower())
            if old:
                ids[t["tab"]] = old["properties"]["sheetId"]
                name = f"{t['tab'][:60]} (backup {datetime.now(timezone.utc):%b %d %H.%M.%S} UTC)"
                setup += wipe(old, t, new_id(), name, len(found))
                backups.append(name)
            else:
                ids[t["tab"]] = new_id()
                setup.append({"addSheet": {"properties": {"title": t["tab"], "sheetId": ids[t["tab"]], "gridProperties": t["_grid"]}}})
        requests = setup + design.compile_design(spec, refs, ids)
        plan = {"layout": design.summary(spec), "names": refs}
        if dry_run:
            return {"dry_run": "valid; nothing was changed", "would_replace": clash, **plan}
        if clash and not replace:
            raise SheetError(f"{clash} already exist. Use new names, or --replace to redesign them in place "
                             "(the old version is kept as a hidden backup tab).")
        polish = [r for r in requests if "updateChartSpec" in r]
        self.call("POST", ":batchUpdate", json={"requests": [r for r in requests if r not in polish]})
        if polish:      # only sticks once the chart exists
            self.call("POST", ":batchUpdate", json={"requests": polish})
        return {"built": [t["tab"] for t in spec["tabs"]], "backups": backups, **plan,
                "check": {t["tab"]: review.audit(self.grid(t["tab"])) for t in spec["tabs"]}}

    def try_formulas(self, formulas):
        """Evaluate formulas in a temporary tab, which is always removed."""
        if not (isinstance(formulas, list) and formulas and all(isinstance(f, str) and f.startswith("=") for f in formulas)):
            raise SheetError('stdin must be a JSON list of formulas, e.g. ["=SUM(Data!A1:A9)"]')
        sid = random.randrange(1, 2**31 - 1)
        tab = f"try {sid}"
        self.call("POST", ":batchUpdate", json={"requests": [{"addSheet": {"properties": {
            "sheetId": sid, "title": tab, "hidden": True}}}]})
        try:
            out = []
            for f in formulas:
                self.call("PUT", f"/values/{quote(f'{tab}!A1', safe='')}", params={"valueInputOption": "USER_ENTERED"},
                          json={"values": [[f]]})
                g = self.call("GET", params={"ranges": f"{tab}!A1:H10", "includeGridData": "true",
                              "fields": "sheets.data.rowData.values(formattedValue,effectiveValue)"})["sheets"][0]["data"][0]
                rows = [[c.get("formattedValue", "") for c in r.get("values", [])] for r in g.get("rowData", [])]
                first = (g.get("rowData") or [{}])[0].get("values") or [{}]
                error = first[0].get("effectiveValue", {}).get("errorValue")
                out.append({"formula": f, **({"error": error} if error else {"result": rows})})
            return out
        finally:
            self.call("POST", ":batchUpdate", json={"requests": [{"deleteSheet": {"sheetId": sid}}]})

    def render(self, tab, out):
        """Save how a tab looks as PNG pages."""
        ids = {t["tab"]: t["sheetId"] for t in self.info()["tabs"]}
        if tab not in ids:
            raise SheetError(f"no tab named {tab!r}; tabs: {list(ids)}")
        r = self.session.request("GET", EXPORT.format(self.id), timeout=TIMEOUT, params={
            "format": "pdf", "gid": ids[tab], "size": "tabloid", "portrait": "false", "fitw": "true", "gridlines": "false",
            "sheetnames": "false", "printtitle": "false", "pagenumbers": "false", "printnotes": "false", "fzr": "false",
            **{f"{side}_margin": "0.25" for side in ("top", "bottom", "left", "right")}})
        if r.status_code >= 400 or not r.content.startswith(b"%PDF"):
            raise SheetError(f"Google could not export the tab ({r.status_code})")
        stem = Path(out).with_suffix("")
        stem.parent.mkdir(parents=True, exist_ok=True)
        for old in stem.parent.glob(f"{stem.name}-*.png"):
            old.unlink()
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(r.content)
            f.flush()
            subprocess.run(["pdftoppm", "-png", "-r", "90", "-l", "4", f.name, str(stem)], check=True)
        return {"images": sorted(str(p) for p in stem.parent.glob(f"{stem.name}-*.png")), "note": "first 4 pages at most"}


def wipe(old, t, backup_id, backup_name, index):
    """Back up a tab, then empty it in place so links and formulas pointing at it survive."""
    props = old["properties"]
    sid, grid = props["sheetId"], props.get("gridProperties", {})
    rows, cols = max(grid.get("rowCount", 1), t["_grid"]["rowCount"]), max(grid.get("columnCount", 1), t["_grid"]["columnCount"])
    out = [{"duplicateSheet": {"sourceSheetId": sid, "newSheetId": backup_id, "newSheetName": backup_name,
                               "insertSheetIndex": index}},
           {"updateSheetProperties": {"properties": {"sheetId": backup_id, "hidden": True}, "fields": "hidden"}}]
    out += [{"deleteTable": {"tableId": x["tableId"]}} for x in old.get("tables", [])]
    out += [{"deleteConditionalFormatRule": {"sheetId": sid, "index": 0}} for _ in old.get("conditionalFormats", [])]
    out += [{"deleteEmbeddedObject": {"objectId": x[k]}} for group, k in (("charts", "chartId"), ("slicers", "slicerId"))
            for x in old.get(group, [])]
    out += [{"deleteBanding": {"bandedRangeId": x["bandedRangeId"]}} for x in old.get("bandedRanges", [])]
    out += [{"deleteProtectedRange": {"protectedRangeId": x["protectedRangeId"]}} for x in old.get("protectedRanges", [])]
    out += [{"deleteFilterView": {"filterId": x["filterViewId"]}} for x in old.get("filterViews", [])]
    if old.get("basicFilter"):
        out.append({"clearBasicFilter": {"sheetId": sid}})
    out.append({"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {
        "rowCount": rows, "columnCount": cols, "frozenRowCount": 0, "frozenColumnCount": 0}},
        "fields": "gridProperties(rowCount,columnCount,frozenRowCount,frozenColumnCount)"}})
    if old.get("merges"):
        out.append({"unmergeCells": {"range": {"sheetId": sid}}})
    out.append({"updateCells": {"range": {"sheetId": sid}, "fields": "*"}})
    return out + [{"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": d, "startIndex": 0, "endIndex": n},
                   "properties": {"hiddenByUser": False}, "fields": "hiddenByUser"}} for d, n in (("ROWS", rows), ("COLUMNS", cols))]


def read_rows(stream):
    try:
        rows = json.load(stream)
    except ValueError as e:
        raise SheetError(f"stdin is not valid JSON: {e}")
    if not (isinstance(rows, list) and rows and all(isinstance(r, list) for r in rows) and any(rows)):
        raise SheetError("stdin must be a non-empty JSON list of rows, each row a list")
    return rows


def connect():
    if os.environ.get("SHEET_FIXTURE"):
        from fixture import FixtureSheet
        return FixtureSheet(os.environ["SHEET_FIXTURE"])
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    key, sheet_id = os.environ.get("SHEET_KEY"), os.environ.get("SHEET_ID")
    if not key or not sheet_id:
        raise SheetError("no Google Sheet is configured; the user must run ./sandbox sheet-setup")
    creds = service_account.Credentials.from_service_account_file(key, scopes=[SCOPE])
    return Sheet(AuthorizedSession(creds), sheet_id)


# What a review may still do to a page: make it readable and repair values. It may not add rules, lists, pages or parts.
READABLE = {"repeatCell", "updateDimensionProperties", "autoResizeDimensions", "updateBorders", "updateSheetProperties", "updateCells"}


def shape_of(spec):
    """The parts of a design: what a review may neither add nor remove. Looks, sizes and wording are left out."""
    def part(b):
        columns = [[c.get("name"), c.get("type"), sorted(map(str, c.get("options") or []))] for c in b.get("columns", []) if isinstance(c, dict)]
        return [b.get("type"), b.get("name"), columns, len(b.get("items") or []), len(b.get("rows") or []), len(b.get("rules") or b.get("highlight") or [])]
    return json.dumps([[t.get("tab"), [part(b) for b in t.get("blocks", []) if isinstance(b, dict)]] for t in spec["tabs"]])


def changed_pages(a, s, spec, requests):
    if a.cmd == "build":
        return [t["tab"] for t in spec["tabs"]]
    if a.cmd == "batch":
        ids = set(re.findall(r'"sheetId": (\d+)', json.dumps(requests)))
        return [t["tab"] for t in s.info()["tabs"] if str(t["sheetId"]) in ids]
    if a.cmd in ("edit", "add-tab"):
        return [getattr(a, "tab", None) or a.title]
    return [a.range.rpartition("!")[0].strip("'").replace("''", "'") or a.range]


def within_review(a, s, spec, requests):
    """The final review repairs what was listed. It cannot widen the job."""
    pages = json.loads(os.environ["SHEET_REVIEW"])
    if a.cmd in ("add-tab", "clear", "append") or not set(changed_pages(a, s, spec, requests)) <= set(pages):
        raise SheetError(f"this is a review of {pages}; it may only repair the listed problems there")
    kinds = {k for r in requests or [] for k in r} if a.cmd == "batch" else set()
    if kinds - READABLE or "dataValidation" in json.dumps(requests if a.cmd == "batch" else []):
        raise SheetError("a review may not add rules, lists or parts; it may only make the page readable or repair values")
    if a.cmd == "edit" and {x.get("op") for x in requests} - {"style", "width", "set_cell", "number_format", "borders"}:
        raise SheetError("a review may only use style, width, number_format, borders and set_cell")
    if a.cmd == "build":
        old = next((json.loads(x).get("shape") for x in reversed(CHANGED.read_text().splitlines()) if "shape" in x), None) if CHANGED.exists() else None
        if shape_of(spec) != old:
            raise SheetError("a review may not add or remove parts of the design; keep its parts and only repair the listed problems")


def main():
    p = argparse.ArgumentParser(prog="sheet", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info", help="title, tabs and sizes")
    c = sub.add_parser("read", help="print rows as JSON")
    c.add_argument("range")
    c.add_argument("--formulas", action="store_true", help="show formulas instead of results")
    c = sub.add_parser("write", help="write rows from stdin, starting at the range's first cell")
    c.add_argument("range")
    c.add_argument("--overwrite", action="store_true", help="allow replacing existing data")
    c.add_argument("--raw", action="store_true", help="store text as is; no formulas or dates")
    c = sub.add_parser("append", help="add rows from stdin after a tab's existing table")
    c.add_argument("range")
    c.add_argument("--raw", action="store_true")
    c = sub.add_parser("clear", help="empty a range (prints what was removed)")
    c.add_argument("range")
    c = sub.add_parser("add-tab", help="create a tab")
    c.add_argument("title")
    c = sub.add_parser("profile", help="columns, types, categories and repeated facts of a tab")
    c.add_argument("tab")
    c = sub.add_parser("audit", help="find errors and anything that makes a tab hard to use")
    c.add_argument("tab")
    c = sub.add_parser("build", help="build designed tabs from a JSON file, all or nothing")
    c.add_argument("file")
    c.add_argument("--dry-run", action="store_true", help="check the design and show the layout only")
    c.add_argument("--replace", action="store_true", help="redesign existing tabs; keeps hidden backups")
    c = sub.add_parser("render", help="save pictures of a tab, to look at your work")
    c.add_argument("tab")
    c.add_argument("--out", default="/tmp/render/page.png")
    c = sub.add_parser("batch", help="send raw Sheets API batchUpdate requests from stdin")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--allow-risky", action="store_true", help="permit requests that change or delete contents")
    c = sub.add_parser("edit", help="common edits to a page, done and verified in one go; steps as JSON on stdin",
                       formatter_class=argparse.RawDescriptionHelpFormatter, epilog=Path(__file__).resolve().with_name("edits.md").read_text().replace("%", "%%"))
    c.add_argument("tab")
    c.add_argument("--allow-delete", action="store_true", help="the user asked for these entries to be removed")
    sub.add_parser("try", help="test a JSON list of formulas from stdin without changing anything")
    a = p.parse_args()
    try:
        if os.environ.get("SHEET_READ_ONLY") and a.cmd in WRITES and not getattr(a, "dry_run", False):
            raise SheetError("this run is for planning only; nothing may be changed")
        rows = read_rows(sys.stdin) if a.cmd in ("write", "append") else None
        spec = json.loads(Path(a.file).read_text()) if a.cmd == "build" else None
        requests = json.load(sys.stdin) if a.cmd in ("batch", "try", "edit") else None
        s = connect()
        if os.environ.get("SHEET_REVIEW") and a.cmd in WRITES and not getattr(a, "dry_run", False):
            within_review(a, s, spec, requests)
        shape = shape_of(spec) if spec else None
        out = {"info": lambda: s.info(),
               "read": lambda: s.read(a.range, a.formulas),
               "write": lambda: s.write(a.range, rows, a.overwrite, a.raw),
               "append": lambda: s.append(a.range, rows, a.raw),
               "clear": lambda: s.clear(a.range),
               "add-tab": lambda: s.add_tab(a.title),
               "profile": lambda: review.profile(s.grid(a.tab)),
               "audit": lambda: review.audit(s.grid(a.tab)),
               "build": lambda: s.build(spec, a.replace, a.dry_run),
               "try": lambda: s.try_formulas(requests),
               "edit": lambda: edits.run(s, a.tab, requests, lambda _: a.allow_delete) or "needs --allow-delete",
               "render": lambda: s.render(a.tab, a.out),
               "batch": lambda: s.batch(requests, a.allow_risky, a.dry_run)}[a.cmd]()
        if a.cmd in WRITES and not getattr(a, "dry_run", False):
            # Small edits prove themselves; new designs and replaced contents deserve a look.
            if a.cmd in ("build", "clear") or getattr(a, "allow_risky", False) or getattr(a, "overwrite", False) \
                    or (a.cmd == "batch" and not out.get("contents_unchanged")):
                with open(CHANGED, "a") as f:
                    f.write(json.dumps({"pages": changed_pages(a, s, spec, requests), **({"shape": shape} if shape else {})}) + "\n")
        print(json.dumps(out, ensure_ascii=False, indent=1 if a.cmd in ("info", "audit", "build", "profile") else None))
    except Exception as e:  # any failure becomes one readable line for the agent
        sys.exit(f"sheet: {e}")


if __name__ == "__main__":
    main()
