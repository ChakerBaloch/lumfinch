"""An imitation of one Google spreadsheet that really carries out the requests used by designs."""
import copy
import re

import edits
import fixture


class Google:
    id = "BOOK"

    def __init__(self, tabs, formulas=None):
        self.tabs, self.sent, self.extra, self.harm = {}, [], formulas or {}, None
        for i, (title, rows) in enumerate(tabs.items(), 1):
            raw = copy.deepcopy(fixture.grid(rows).sheet)
            n = max(map(len, rows))
            raw["properties"] = {"title": title, "sheetId": i, "gridProperties": {"rowCount": len(rows) + 20, "columnCount": n + 2}}
            raw["data"][0]["columnMetadata"] = [{"pixelSize": 100} for _ in range(n + 2)]
            raw["conditionalFormats"] = []
            self.tabs[i] = raw
            for r in range(len(rows) + 20):
                self.cells(i, r)

    def raw(self, title):
        return next(t for t in self.tabs.values() if t["properties"]["title"] == title)

    def info(self):
        return {"title": "Book", "tabs": [{"tab": t["properties"]["title"], "sheetId": i} for i, t in self.tabs.items()]}

    def page(self, title):
        raw = copy.deepcopy(self.raw(title.strip("'")))
        for r in raw["data"][0]["rowData"]:
            for x in r.get("values", []):
                if "formulaValue" in x.get("userEnteredValue", {}):
                    x["effectiveValue"] = {"numberValue": self.work_out(raw, x["userEnteredValue"]["formulaValue"])}
        for r in raw["data"][0]["rowData"]:
            for x in r.get("values", []):       # Google works out the look that results from what was set
                if x.get("userEnteredFormat", {}).get("wrapStrategy"):
                    x.setdefault("effectiveFormat", {})["wrapStrategy"] = x["userEnteredFormat"]["wrapStrategy"]
                if x.get("userEnteredFormat", {}).get("textFormat"):
                    x.setdefault("effectiveFormat", {}).setdefault("textFormat", {}).update(x["userEnteredFormat"]["textFormat"])
        return raw

    @staticmethod
    def work_out(raw, formula):
        """The few functions that designs use, on a range of one column."""
        m = re.search(r"(COUNTIF|COUNTA|SUM|AVERAGE|MIN|MAX)\(([A-Z]+)(\d+):[A-Z]+(\d*)(?:,\"(.*?)\")?\)", formula)
        how, col, a, z, wanted = m.groups()
        c = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(col))) - 1
        rows = raw["data"][0]["rowData"][int(a) - 1:int(z) if z else None]
        found = [r["values"][c] for r in rows if c < len(r.get("values", [])) and r["values"][c].get("formattedValue")]
        numbers = [x["effectiveValue"]["numberValue"] for x in found if "numberValue" in x["effectiveValue"]]
        return {"COUNTIF": sum(edits.fold(x["formattedValue"]) == edits.fold(wanted or "") for x in found), "COUNTA": len(found), "SUM": sum(numbers),
                "AVERAGE": sum(numbers) / max(1, len(numbers)), "MIN": min(numbers, default=0), "MAX": max(numbers, default=0)}[how]

    def read(self, rng, formulas=False):
        return [[x.get("formattedValue", "") for x in r["values"]] for r in self.raw(rng.strip("'"))["data"][0]["rowData"]]

    def values(self, tab):
        return self.read(tab)

    def formulas(self):
        return self.extra

    def render(self, *_):
        return {"images": ["/tmp/none.png"]}

    def cells(self, sid, r):
        raw = self.tabs[sid]
        rows, n = raw["data"][0]["rowData"], raw["properties"]["gridProperties"]["columnCount"]
        while len(rows) <= r:
            rows.append({"values": []})
        rows[r].setdefault("values", [])
        rows[r]["values"] += [{} for _ in range(n - len(rows[r]["values"]))]
        return rows[r]["values"]

    @staticmethod
    def typed(x, entered):
        for k in ("userEnteredValue", "effectiveValue", "formattedValue"):
            x.pop(k, None)
        if entered:
            x["userEnteredValue"] = copy.deepcopy(entered)
            if "formulaValue" in entered:
                x.update(effectiveValue={"numberValue": 7}, formattedValue="7")
            else:
                x.update(effectiveValue=copy.deepcopy(entered), formattedValue=str(next(iter(entered.values()))))

    def call(self, method, path="", **kw):
        if method == "GET":
            return {"sheets": []}
        requests = kw["json"]["requests"]
        self.sent.append(requests)
        for r in requests:
            (name, b), = r.items()
            getattr(self, "do_" + name)(b)
        if self.harm:
            harm, self.harm = self.harm, None
            harm(self)
        return {}

    def area(self, rng, sid=None):
        for r in range(rng["startRowIndex"], rng["endRowIndex"]):
            row = self.cells(rng["sheetId"], r)
            first = rng.get("startColumnIndex", 0)      # left out, it means the whole row
            for c in range(first, rng.get("endColumnIndex", len(row))):
                yield r - rng["startRowIndex"], c - first, row[c]

    def do_insertDimension(self, b):
        g, raw = b["range"], self.tabs[b["range"]["sheetId"]]
        a, n = g["startIndex"], g["endIndex"] - g["startIndex"]
        assert g["dimension"] == "ROWS"
        raw["data"][0]["rowData"][a:a] = [{"values": []} for _ in range(n)]
        raw["properties"]["gridProperties"]["rowCount"] += n
        self.cells(g["sheetId"], a + n)

    def do_deleteDimension(self, b):
        g, raw = b["range"], self.tabs[b["range"]["sheetId"]]
        a, z, size = g["startIndex"], g["endIndex"], raw["properties"]["gridProperties"]
        if g["dimension"] == "ROWS":
            del raw["data"][0]["rowData"][a:z]
            size["rowCount"] -= z - a
        else:
            for r in raw["data"][0]["rowData"]:
                del r.get("values", [])[a:z]
            del raw["data"][0]["columnMetadata"][a:z]
            size["columnCount"] -= z - a

    def do_appendDimension(self, b):
        raw = self.tabs[b["sheetId"]]
        raw["properties"]["gridProperties"]["columnCount"] += b["length"]
        raw["data"][0]["columnMetadata"] += [{"pixelSize": 100} for _ in range(b["length"])]
        for r in range(len(raw["data"][0]["rowData"])):
            self.cells(b["sheetId"], r)

    def do_moveDimension(self, b):
        s, to, raw = b["source"], b["destinationIndex"], self.tabs[b["source"]["sheetId"]]
        a, z = s["startIndex"], s["endIndex"]
        assert s["dimension"] == "COLUMNS" and not a <= to <= z - 1 + 0 or to in (a, z)
        for r in range(len(raw["data"][0]["rowData"])):
            self.cells(s["sheetId"], r)
        for line in [r["values"] for r in raw["data"][0]["rowData"]] + [raw["data"][0]["columnMetadata"]]:
            part = line[a:z]
            del line[a:z]
            at = to - (z - a) if to > a else to
            line[at:at] = part

    def do_cutPaste(self, b):
        s, to = b["source"], b["destination"]
        x = self.cells(s["sheetId"], s["startRowIndex"])[s["startColumnIndex"]]
        y = self.cells(to["sheetId"], to["rowIndex"])[to["columnIndex"]]
        y.clear()
        y.update(copy.deepcopy(x))
        x.clear()

    def do_sortRange(self, b):
        g = b["range"]
        rows = [self.cells(g["sheetId"], r) for r in range(g["startRowIndex"], g["endRowIndex"])]
        k, lo, hi = b["sortSpecs"][0]["dimensionIndex"], g["startColumnIndex"], g["endColumnIndex"]
        parts = sorted((copy.deepcopy(r[lo:hi]) for r in rows), key=lambda p: p[k - lo]["userEnteredValue"]["numberValue"])
        for r, p in zip(rows, parts):
            r[lo:hi] = p

    def do_updateCells(self, b):
        fields = re.sub(r"\(.*?\)", "", b["fields"]).split(",")
        given = b.get("rows", [])
        for i, j, x in self.area(b["range"]):
            cell = ((given[i] if i < len(given) else {}).get("values") or [])
            cell = cell[j] if j < len(cell) else {}
            for f in fields:
                if f == "userEnteredValue":
                    self.typed(x, cell.get(f))
                elif f in cell:
                    x[f] = copy.deepcopy(cell[f])
                else:
                    x.pop(f, None)

    def do_repeatCell(self, b):
        for *_, x in self.area(b["range"]):
            for f in b["fields"].split(","):
                *path, last = f.split(".")
                src, dst = b["cell"], x
                for k in path:
                    src, dst = src.get(k, {}), dst.setdefault(k, {})
                if last in src:
                    dst[last] = copy.deepcopy(src[last])

    def do_pasteData(self, b):
        at, v = b["coordinate"], b["data"]
        assert "\n" not in v and "\t" not in v
        self.typed(self.cells(at["sheetId"], at["rowIndex"])[at["columnIndex"]], {"stringValue": v})

    def do_setDataValidation(self, b):
        for *_, x in self.area(b["range"]):
            x["dataValidation"] = b["rule"]

    def do_updateDimensionProperties(self, b):
        g = b["range"]
        if g["dimension"] == "COLUMNS":
            for m in self.tabs[g["sheetId"]]["data"][0]["columnMetadata"][g["startIndex"]:g["endIndex"]]:
                for f in b["fields"].split(","):
                    m[f] = b["properties"][f]

    def do_updateSheetProperties(self, b):
        n = b["properties"].get("gridProperties", {}).get("frozenRowCount")
        self.tabs[b["properties"]["sheetId"]]["properties"]["gridProperties"]["frozenRowCount"] = n

    def do_addConditionalFormatRule(self, b):
        g = b["rule"]["ranges"][0]
        self.tabs[g["sheetId"]]["conditionalFormats"].insert(b["index"], b["rule"])

    def do_deleteConditionalFormatRule(self, b):
        del self.tabs[b["sheetId"]]["conditionalFormats"][b["index"]]

    def do_updateBorders(self, b):
        pass

    do_autoResizeDimensions = do_updateBorders


def entries(raw):
    """The entries as {column: text}, whatever their order."""
    p = edits.Page(raw)
    return sorted(str(sorted((n, p.cell(r, c)["t"]) for c, n in enumerate(p.names()))) for r in p.of("data"))


def everything(raw):
    """All that a person could see or has set, for comparing before and after an undo."""
    def tidy(f):
        return {k: v for k, v in ((k, tidy(v) if isinstance(v, dict) else v) for k, v in f.items()) if v not in ({}, None)}
    cells = {(r, c): (x.get("userEnteredValue"), tidy(x.get("userEnteredFormat", {})), x.get("dataValidation"))
             for r, row in enumerate(raw["data"][0]["rowData"]) for c, x in enumerate(row.get("values", []))}
    return ({k: v for k, v in cells.items() if v != (None, {}, None)}, [(m["pixelSize"], bool(m.get("hiddenByUser"))) for m in raw["data"][0]["columnMetadata"]],
            raw["conditionalFormats"], raw["properties"]["gridProperties"].get("frozenRowCount", 0))
