"""A read-only stand-in for a Google Sheet, loaded from JSON: {"title": ..., "tabs": {"Name": [[...]]}}."""
import datetime
import json
import re
from pathlib import Path

import edits
import review


def shown(v):
    return "" if v is None else str(v)


def grid(rows):
    def cell(v, head):
        if v in (None, ""):
            return {}
        value = {"boolValue": v} if isinstance(v, bool) else {"numberValue": v} if isinstance(v, (int, float)) else {"stringValue": v}
        if isinstance(v, str) and re.match(r"[td]:", v):    # "t:9:30 AM" is a real time, "d:2027-01-30" a real date
            minutes, day = edits.text_minutes(v[2:]), edits.text_date(v[2:])
            number = minutes / 1440 if v[0] == "t" else (day - datetime.date(1899, 12, 30)).days
            return {"userEnteredValue": {"numberValue": number}, "effectiveValue": {"numberValue": number}, "formattedValue": v[2:],
                    "effectiveFormat": {"numberFormat": {"type": "TIME" if v[0] == "t" else "DATE"}, "textFormat": {"bold": head, "fontSize": 10}}}
        if isinstance(v, str) and v.startswith("**"):     # "**Monday" is a bold heading
            v, head = v[2:], True
            value = {"stringValue": v}
        error = isinstance(v, str) and re.match(r"#(REF|N/A|VALUE|DIV/0|NAME)", v)
        return {"userEnteredValue": value, "formattedValue": shown(v), "effectiveValue": {"errorValue": {}} if error else value,
                "effectiveFormat": {"textFormat": {"bold": head, "fontSize": 10}}}
    return review.Grid({"properties": {}, "data": [{
        "rowData": [{"values": [cell(v, i == 0) for v in r]} for i, r in enumerate(rows)],
        "columnMetadata": [{"pixelSize": 100}] * max(map(len, rows))}]})


class FixtureSheet:
    def __init__(self, path):
        self.data = json.loads(Path(path).read_text())

    def info(self):
        return {"title": self.data["title"], "locale": "en_US", "tabs": [
            {"tab": t, "rowCount": len(r), "columnCount": max(map(len, r))} for t, r in self.data["tabs"].items()]}

    def rows(self, tab):
        tab = tab.strip("'")
        if tab not in self.data["tabs"]:
            raise ValueError(f"no tab named {tab!r}; tabs: {list(self.data['tabs'])}")
        return self.data["tabs"][tab]

    def read(self, rng, formulas=False):
        return [[shown(v) for v in r] for r in self.rows(rng.split("!")[0])]     # always the whole tab

    def pages(self, tabs):
        return {t: self.page(t) for t in tabs}

    def page(self, tab):
        raw = grid(self.rows(tab)).sheet
        size = {"rowCount": len(self.rows(tab)) + 20, "columnCount": max(map(len, self.rows(tab)))}
        return {**raw, "properties": {"title": tab, "sheetId": 1, "gridProperties": size}}

    def grid(self, tab):
        return grid(self.rows(tab))

    def __getattr__(self, name):
        def refuse(*_, **__):
            raise ValueError("not available in this practice sheet; only info, read, profile and audit work")
        return refuse
