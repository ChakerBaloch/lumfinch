"""Turns a page design (JSON) into one atomic Google Sheets batchUpdate.

The author says what a page contains; this module decides where every cell goes, so
formulas refer to names such as {people.Status} and never to guessed addresses.
See /app/skills/design-sheet/SKILL.md for the format.
"""
import math
import random
import re
from datetime import date, datetime

FONT = "Inter"
INK, MUTED, FAINT, LINE, CARD, WHITE = "#1F2933", "#52606D", "#6B7785", "#E4E7EB", "#F7F8FA", "#FFFFFF"
THEMES = {"ocean": ("#1D4ED8", "#E8EEFC"), "forest": ("#0F766E", "#E3F3F1"), "plum": ("#7E3AA8", "#F3EAF8"),
          "slate": ("#334155", "#E9EDF2"), "amber": ("#B45309", "#FCF1E1")}
TONES = {"good": ("#DCF3E4", "#14663A"), "warn": ("#FDF0CC", "#7A4D00"), "bad": ("#FBE0DF", "#9B1C1C"),
         "info": ("#DFEBFD", "#1E4699"), "neutral": ("#E9EDF2", "#46525F")}
SERIES = ["#94A3B8", "#F59E0B", "#0EA5A4", "#A855F7"]
FORMATS = {"integer": ("NUMBER", "#,##0"), "number": ("NUMBER", "#,##0.00"), "currency": ("CURRENCY", "$#,##0.00"),
           "percent": ("PERCENT", "0.0%"), "date": ("DATE", "ddd, mmm d, yyyy"), "time": ("TIME", "h:mm am/pm"),
           "datetime": ("DATE_TIME", "mmm d, yyyy h:mm am/pm")}
WIDTHS = {"integer": 90, "number": 100, "currency": 110, "percent": 90, "date": 140, "time": 90,
          "datetime": 180, "checkbox": 80}
NUMERIC = ("integer", "number", "currency", "percent")
TYPES = set(FORMATS) | {"text", "longtext", "status", "choice", "checkbox", "link"}
CHARTS = {"bar", "column", "stacked", "stacked100", "line", "area", "combo", "donut"}
REF = re.compile(r"\{([A-Za-z_]\w*)\.([^{}]+)\}")


class SpecError(Exception):
    pass


def need(ok, message):
    if not ok:
        raise SpecError(message)


def known(obj, allowed, where):
    need(isinstance(obj, dict), f"{where} must be an object")
    extra = set(obj) - set(allowed.split())
    need(not extra, f"{where}: unknown field {sorted(extra)}; allowed: {allowed}")


def letter(col):
    name, col = "", col + 1
    while col:
        col, rem = divmod(col - 1, 26)
        name = chr(65 + rem) + name
    return name


def quoted(tab):
    return "'" + tab.replace("'", "''") + "'"


def color(hex_):
    return {"rgbColor": {k: int(hex_[i:i + 2], 16) / 255 for k, i in (("red", 1), ("green", 3), ("blue", 5))}}


def style(bg=WHITE, ink=INK, size=11, bold=False, align=None, wrap=False, kind=None, pattern=None, borders=None):
    f = {"verticalAlignment": "MIDDLE",
         "wrapStrategy": "WRAP" if wrap else "OVERFLOW_CELL",
         "textFormat": {"fontFamily": FONT, "fontSize": size, "bold": bold, "foregroundColorStyle": color(ink)}}
    if bg != WHITE:     # painting cells white would hide the gridlines people edit by
        f["backgroundColorStyle"] = color(bg)
    if align:
        f["horizontalAlignment"] = align.upper()
    if kind in FORMATS:
        t, p = FORMATS[kind]
        f["numberFormat"] = {"type": t, "pattern": pattern or p}
    if borders:
        f["borders"] = {side: {"style": s, "colorStyle": color(c)} for side, (s, c) in borders.items()}
    return f


def serial(value, kind):
    """Dates and times as the numbers Sheets stores, so they sort and calculate."""
    if kind == "time":
        for p in ("%I:%M %p", "%H:%M", "%H:%M:%S"):
            try:
                t = datetime.strptime(value.strip().upper(), p)
                return (t.hour * 3600 + t.minute * 60 + t.second) / 86400
            except ValueError:
                pass
        raise SpecError(f"{value!r} is not a time; use 8:15 AM or 14:30")
    try:
        d = datetime.fromisoformat(value.strip()) if kind == "datetime" else \
            datetime.combine(date.fromisoformat(value.strip()), datetime.min.time())
    except ValueError:
        raise SpecError(f"{value!r} is not a {kind}; use ISO form such as 2027-01-30")
    delta = d - datetime(1899, 12, 30)
    return delta.days + delta.seconds / 86400


def typed(value, kind, where):
    if value is None or value == "":
        return {}
    if isinstance(value, str) and value.startswith("="):
        return {"formulaValue": value}
    if isinstance(value, bool):
        return {"boolValue": value}
    if kind == "checkbox":
        raise SpecError(f"{where}: a checkbox needs true or false, not {value!r}")
    if kind in ("date", "time", "datetime") and isinstance(value, str):
        return {"numberValue": serial(value, kind)}
    if isinstance(value, (int, float)):
        return {"numberValue": value}
    need(isinstance(value, str), f"{where}: unsupported value {value!r}")
    need(kind not in NUMERIC, f"{where}: {value!r} is text in a {kind} column; use a number or leave it blank")
    return {"stringValue": value}


def text_px(value, size=11):
    return max((len(line) for line in str(value).split("\n")), default=0) * size * 0.68


# --- Layout: decide where everything goes -----------------------------------

def check_table(b, where, view):
    known(b, "type name title columns rows spare_rows highlight filter totals" if not view else
          "type name title columns formula max_rows highlight", where)
    need(re.fullmatch(r"[A-Za-z_]\w*", b.get("name", "")) and b["name"] not in ("row", "control"),
         f"{where}: 'name' must be one word (letters, digits, _), and not 'row' or 'control'")
    need(isinstance(b.get("columns"), list) and b["columns"], f"{where}: 'columns' is required")
    names = []
    for c in b["columns"]:
        known(c, "name type width align options formula input note dim_repeats scale pattern", f"{where} column")
        need(c.get("name"), f"{where}: every column needs a name")
        need(c.setdefault("type", "text") in TYPES, f"{where}.{c['name']}: type must be one of {sorted(TYPES)}")
        if c["type"] == "status":
            need(isinstance(c.get("options"), dict) and c["options"] and set(c["options"].values()) <= set(TONES),
                 f"{where}.{c['name']}: status needs options like {{\"Done\":\"good\"}}; tones: {sorted(TONES)}")
        if c["type"] == "choice":
            need(isinstance(c.get("options"), list) and c["options"], f"{where}.{c['name']}: choice needs an options list")
        names.append(c["name"])
    need(len(set(names)) == len(names), f"{where}: duplicate column names")
    if view:
        need(str(b.get("formula", "")).startswith("="), f"{where}: a view needs one spilling 'formula'")
        need(isinstance(b.get("max_rows"), int) and b["max_rows"] > 0, f"{where}: a view needs 'max_rows'")
        need(not any("formula" in c for c in b["columns"]), f"{where}: view columns cannot have formulas")
        return
    need(isinstance(b.get("rows"), list) and (b["rows"] or b.get("spare_rows")), f"{where}: 'rows' is required")
    inputs = [c for c in b["columns"] if "formula" not in c]
    for i, r in enumerate(b["rows"], 1):
        if isinstance(r, dict):
            known(r, "section detail" if "section" in r else "cells style", f"{where} row {i}")
            if "section" in r:
                continue
            need(r.get("style") in (None, "muted", "strong"), f"{where} row {i}: style is muted or strong")
        cells = r.get("cells") if isinstance(r, dict) else r
        need(isinstance(cells, list) and len(cells) == len(inputs),
             f"{where} row {i}: needs {len(inputs)} values, for {[c['name'] for c in inputs]} "
             "(columns with a formula are filled in for you)")
        for c, v in zip(inputs, cells):
            if c["type"] in ("status", "choice") and v not in (None, "") and not str(v).startswith("="):
                need(v in c["options"], f"{where} row {i}: {v!r} is not an option of {c['name']}: {list(c['options'])}")
    for name in b.get("totals", {}):
        need(name in names, f"{where}: totals names unknown column {name!r}")
        need(b["totals"][name] in ("sum", "average", "count"), f"{where}: a total is sum, average or count")


def has_sections(b):
    return any(isinstance(r, dict) and "section" in r for r in b.get("rows", []))


def split(widths, n):
    """Cut columns into n side-by-side groups of similar pixel width."""
    total, cuts, run = sum(widths), [0], 0
    for i, w in enumerate(widths[:-1], 1):
        run += w
        left = n - len(cuts)
        if left and (run >= total * len(cuts) / n - w / 2 or len(widths) - i == left):
            cuts.append(i)
    return list(zip(cuts, cuts[1:] + [len(widths)]))


def plan(spec):
    known(spec, "theme tabs", "design")
    need(isinstance(spec.get("tabs"), list) and spec["tabs"], "design: 'tabs' is required")
    need(spec.setdefault("theme", "ocean") in THEMES, f"theme must be one of {sorted(THEMES)}")
    refs, titles = {"control": {}}, set()
    for t in spec["tabs"]:
        known(t, "tab blocks freeze_columns", "tab")
        need(t.get("tab") and t["tab"].lower() not in titles, "every tab needs its own 'tab' name")
        titles.add(t["tab"].lower())
        need(isinstance(t.get("blocks"), list) and t["blocks"], f"{t['tab']}: 'blocks' is required")
        lay_out(t, refs)
    return refs


def lay_out(t, refs):
    tab, blocks = t["tab"], t["blocks"]
    grids = [b for b in blocks if isinstance(b, dict) and b.get("type") in ("table", "view")]
    for b in grids:
        check_table(b, f"{tab}/{b.get('name', b['type'])}", b["type"] == "view")
    ncols = max([len(b["columns"]) for b in grids] + [4 if not grids else 2])
    widths = [0] * ncols
    for b in grids:
        inputs = [i for i, c in enumerate(b["columns"]) if "formula" not in c]
        for i, c in enumerate(b["columns"]):
            w = c.get("width")
            if not w:
                w = max(WIDTHS.get(c["type"], 80), text_px(c["name"]) + 26)
                if c["type"] not in WIDTHS and i in inputs:
                    cells = [r.get("cells") if isinstance(r, dict) else r for r in b.get("rows", [])]
                    seen = [text_px(x[inputs.index(i)]) + 26 for x in cells if x and x[inputs.index(i)] is not None]
                    w = min(320, max([w] + seen))
                elif c["type"] in ("text", "longtext", "status", "choice"):
                    w = max(w, 260 if c["type"] == "longtext" else 150)
            need(30 <= w <= 800, f"{tab}: column {c['name']} width must be 30 to 800")
            widths[i] = max(widths[i], round(w))
    widths = [w or 160 for w in widths]
    if any(b.get("type") == "charts" for b in blocks):
        while sum(widths) < 760:
            widths.append(min(160, max(40, 760 - sum(widths))))
    t["_widths"], row = widths, 0
    for n, b in enumerate(blocks):
        where = f"{tab} block {n + 1}"
        kind = b.get("type") if isinstance(b, dict) else None
        b_row = b["_row"] = row
        if kind == "title":
            known(b, "type text subtitle _row", where)
            need(b.get("text"), f"{where}: title needs text")
            row += 2 if b.get("subtitle") else 1
        elif kind == "note":
            known(b, "type text _row", where)
            need(b.get("text"), f"{where}: note needs text")
            row += 1
        elif kind == "kpis":
            known(b, "type items _row", where)
            need(b.get("items"), f"{where}: kpis needs items")
            for k in b["items"]:
                known(k, "label value type pattern tone", where)
                need(k.get("label") and "value" in k, f"{where}: a KPI needs label and value")
                need(k.get("tone") in (None, *TONES), f"{where}: tone must be one of {sorted(TONES)}")
            per = min(len(widths), max(1, int(sum(widths) // 130)), 6)
            b["_lines"] = [b["items"][i:i + per] for i in range(0, len(b["items"]), per)]
            row += 2 * len(b["_lines"])
        elif kind == "controls":
            known(b, "type items _row", where)
            need(b.get("items"), f"{where}: controls needs items")
            for i, c in enumerate(b["items"]):
                known(c, "name label options options_from value help", where)
                need(c.get("name") and c.get("label") and "value" in c, f"{where}: a control needs name, label, value")
                need(bool(c.get("options")) != bool(c.get("options_from")), f"{where}: give options or options_from")
                need(not c.get("options") or c["value"] in c["options"], f"{where}: value must be one of the options")
                need(c["name"] not in refs["control"], f"{where}: control {c['name']!r} already exists")
                refs["control"][c["name"]] = f"{quoted(tab)}!$B${row + i + 1}"
            row += len(b["items"])
        elif kind in ("table", "view"):
            need(b["name"] not in refs, f"{where}: the name {b['name']!r} is already used")
            row += 1 if b.get("title") else 0
            b["_head"] = row
            size = b["max_rows"] if kind == "view" else len(b["rows"]) + b.get("spare_rows", 0)
            b["_first"], b["_end"] = row + 1, row + 1 + size
            refs[b["name"]] = {c["name"]: f"{quoted(tab)}!${letter(i)}${b['_first'] + 1}:${letter(i)}${b['_end']}"
                               for i, c in enumerate(b["columns"])}
            row = b["_end"] + (1 if b.get("totals") else 0)
        elif kind == "charts":
            known(b, "type items _row", where)
            need(b.get("items"), f"{where}: charts needs items")
            for c in b["items"]:
                known(c, "kind title table x y", where)
                need(c.get("kind") in CHARTS, f"{where}: chart kind must be one of {sorted(CHARTS)}")
                need(c.get("title") and c.get("table") and c.get("x") and c.get("y"), f"{where}: chart needs title, table, x, y")
            b["_per"] = min(len(b["items"]), max(1, sum(widths) // 380), 3)
            row += 14 * math.ceil(len(b["items"]) / b["_per"])
        else:
            raise SpecError(f"{where}: type must be title, note, kpis, controls, table, view or charts")
        b["_stop"] = row
        if not (kind == "title" and n + 1 < len(blocks) and blocks[n + 1].get("type") == "note"):
            row += 1
        need(b_row < row, where)
    t["_rows"] = row
    # Tabs people edit keep gridlines and some free space, so they can add their own rows and columns.
    editable = any(b["type"] == "table" for b in blocks)
    t["_grid"] = {"rowCount": row + (20 if editable else 0), "columnCount": len(widths) + (3 if editable else 0),
                  "hideGridlines": not editable}


# --- Compile: turn the layout into API requests ------------------------------

def compile_design(spec, refs, ids):
    """ids maps each tab name to its sheetId. Returns requests that fill empty tabs."""
    tables = {b["name"]: (t, b) for t in spec["tabs"] for b in t["blocks"] if b["type"] in ("table", "view")}
    out = []
    for t in spec["tabs"]:
        out += Tab(t, spec["theme"], refs, ids, tables).requests()
    return out


class Tab:
    def __init__(self, t, theme, refs, ids, tables):
        self.t, self.refs, self.ids, self.tables = t, refs, ids, tables
        self.accent, self.tint = THEMES[theme]
        self.widths, self.sid = t["_widths"], ids[t["tab"]]
        self.cells, self.heights, self.after = {}, {}, []

    def resolve(self, text, b=None, row=None):
        if not isinstance(text, str) or not text.startswith("="):
            return text

        def sub(m):
            group, name = m.groups()
            if group == "row":
                need(b is not None, f"{{row.{name}}} only works inside a table")
                cols = [c["name"] for c in b["columns"]]
                need(name in cols, f"{{row.{name}}}: {b['name']} has no such column; it has {cols}")
                return f"${letter(cols.index(name))}{row + 1}"
            need(group in self.refs, f"{m.group(0)}: no table or view is named {group!r}")
            need(name in self.refs[group], f"{m.group(0)}: unknown name; known: {list(self.refs[group])}")
            return self.refs[group][name]
        return REF.sub(sub, text)

    def range(self, r1, r2, c1, c2):
        return {"sheetId": self.sid, "startRowIndex": r1, "endRowIndex": r2, "startColumnIndex": c1, "endColumnIndex": c2}

    def put(self, row, col, value=None, kind="text", rule=None, note=None, **fmt):
        cell = {"userEnteredFormat": style(kind=kind, **fmt)}
        v = typed(value, kind, f"{self.t['tab']}!{letter(col)}{row + 1}")
        if v:
            cell["userEnteredValue"] = v
        if rule:
            cell["dataValidation"] = rule
        if note:
            cell["note"] = note
        self.cells[row, col] = cell

    def band(self, row, **fmt):
        for c in range(len(self.widths)):
            self.put(row, c, **fmt)

    def conditional(self, rng, formula, bg=None, ink=None):
        f = {}
        if bg:
            f["backgroundColorStyle"] = color(bg)
        if ink:
            f["textFormat"] = {"foregroundColorStyle": color(ink)}
        self.after.append({"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [rng], "booleanRule": {
            "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]}, "format": f}}}})

    def protect(self, rng, why):
        self.after.append({"addProtectedRange": {"protectedRange": {
            "range": rng, "warningOnly": True, "description": why}}})

    def requests(self):
        for b in self.t["blocks"]:
            getattr(self, b["type"])(b)
        n, m = self.t["_rows"], len(self.widths)
        blank = {"userEnteredFormat": style()}
        rows = [{"values": [self.cells.get((r, c), blank) for c in range(m)]} for r in range(n)]
        frozen, cols = self.freeze()
        out = [{"updateSheetProperties": {"properties": {"sheetId": self.sid, "tabColorStyle": color(self.accent),
                "gridProperties": {**self.t["_grid"], "frozenRowCount": frozen, "frozenColumnCount": cols}},
                "fields": "tabColorStyle,gridProperties(rowCount,columnCount,hideGridlines,frozenRowCount,frozenColumnCount)"}},
               {"updateCells": {"range": self.range(0, n, 0, m), "rows": rows,
                                "fields": "userEnteredValue,userEnteredFormat,dataValidation,note"}}]

        def size(dim, i, j, px):
            return {"updateDimensionProperties": {"range": {"sheetId": self.sid, "dimension": dim, "startIndex": i,
                    "endIndex": j}, "properties": {"pixelSize": px}, "fields": "pixelSize"}}
        out += [size("COLUMNS", i, i + 1, w) for i, w in enumerate(self.widths)]
        start = 0
        for r in range(1, n + 1):   # merge equal neighbours into one request
            if r == n or self.heights.get(r, 14) != self.heights.get(start, 14):
                out.append(size("ROWS", start, r, self.heights.get(start, 14)))
                start = r
        return out + self.after

    def freeze(self):
        """Keep the only table's header in view, unless that would eat the screen."""
        blocks, cols = self.t["blocks"], self.t.get("freeze_columns", 0)
        grids = [b for b in blocks if b["type"] in ("table", "view")]
        need(not cols or not any(b["type"] == "kpis" for b in blocks),
             f"{self.t['tab']}: freeze_columns cannot be combined with KPI cards on one tab")
        need(cols < len(self.widths), f"{self.t['tab']}: freeze_columns must leave a column to scroll")
        if len(grids) == 1:
            head = grids[0]["_head"] + 1
            if sum(self.heights.get(r, 14) for r in range(head)) <= 290:
                return head, cols
        first = blocks[0]
        return (first["_stop"] if first["type"] == "title" else 0), cols

    # Blocks

    def title(self, b):
        self.put(b["_row"], 0, self.resolve(b["text"]), size=18, bold=True)
        self.heights[b["_row"]] = 40
        if b.get("subtitle"):
            self.put(b["_row"] + 1, 0, self.resolve(b["subtitle"]), ink=MUTED)
            self.heights[b["_row"] + 1] = 22

    def note(self, b):
        self.put(b["_row"], 0, self.resolve(b["text"]), ink=MUTED)
        self.heights[b["_row"]] = 22

    def kpis(self, b):
        for i, line in enumerate(b["_lines"]):
            row = b["_row"] + 2 * i
            for k, (c1, c2) in zip(line, split(self.widths, len(line))):
                bg, ink = TONES[k["tone"]] if k.get("tone") else (CARD, INK)
                edge = {"left": ("SOLID_THICK", ink if k.get("tone") else self.accent)}
                kind = k.get("type", "integer")
                for c in range(c1, c2):
                    side = edge if c == c1 else None
                    self.put(row, c, k["label"] if c == c1 else None, bg=bg, ink=MUTED, size=10, borders=side)
                    self.put(row + 1, c, self.resolve(k["value"]) if c == c1 else None, kind=kind, align="left",
                             pattern=k.get("pattern"), bg=bg, ink=ink, size=18, bold=True, borders=side)
                if c2 - c1 > 1:
                    self.after += [{"mergeCells": {"range": self.range(r, r + 1, c1, c2), "mergeType": "MERGE_ALL"}}
                                   for r in (row, row + 1)]
            self.heights[row], self.heights[row + 1] = 26, 38
        self.protect(self.range(b["_row"], b["_stop"], 0, len(self.widths)), "Calculated for you")

    def controls(self, b):
        for i, c in enumerate(b["items"]):
            row = b["_row"] + i
            if c.get("options"):
                cond = {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": str(o)} for o in c["options"]]}
            else:
                cond = {"type": "ONE_OF_RANGE", "values": [{"userEnteredValue": self.resolve("=" + c["options_from"])}]}
            edge = {s: ("SOLID", self.accent) for s in ("top", "bottom", "left", "right")}
            self.put(row, 0, c["label"], bold=True)
            self.put(row, 1, c["value"], bg=self.tint, bold=True, borders=edge, note=c.get("help"),
                     rule={"condition": cond, "strict": True, "showCustomUi": True})
            self.heights[row] = 32

    def heading(self, b):
        if b.get("title"):
            self.put(b["_row"], 0, b["title"], size=12, bold=True)
            self.heights[b["_row"]] = 32
        for i, c in enumerate(b["columns"]):
            self.put(b["_head"], i, c["name"], bg=self.tint, bold=True, wrap=True, note=c.get("note"),
                     align=self.align(c), borders={"bottom": ("SOLID_MEDIUM", self.accent)})
        self.heights[b["_head"]] = 34

    @staticmethod
    def align(c):
        return c.get("align") or ("right" if c["type"] in NUMERIC else
                                  "center" if c["type"] in ("status", "checkbox") else "left")

    def rule(self, c):
        if c["type"] == "checkbox":
            return {"condition": {"type": "BOOLEAN"}, "strict": True}
        if c["type"] in ("status", "choice"):
            return {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": str(o)} for o in c["options"]]},
                    "strict": True, "showCustomUi": True}

    def table(self, b):
        self.heading(b)
        blank = [None] * sum("formula" not in c for c in b["columns"])
        line = {"bottom": ("SOLID", LINE)}
        for n, r in enumerate(b["rows"] + [blank] * b.get("spare_rows", 0)):
            row, look = b["_first"] + n, None
            if isinstance(r, dict) and "section" in r:
                for i in range(len(b["columns"])):
                    self.put(row, i, bg=self.tint)
                label = r["section"] + (f"   ·   {r['detail']}" if r.get("detail") else "")
                self.put(row, 0, label, bg=self.tint, ink=self.accent, size=12, bold=True)
                self.heights[row] = 34
                continue
            if isinstance(r, dict):
                r, look = r["cells"], r.get("style")
            values, lines = iter(r), 1
            for i, c in enumerate(b["columns"]):
                v = self.resolve(c["formula"], b, row) if "formula" in c else self.resolve(next(values), b, row)
                wrap = c["type"] in ("text", "longtext")
                if wrap and isinstance(v, str) and not v.startswith("="):
                    lines = max(lines, math.ceil(text_px(v) / (self.widths[i] - 12)), v.count("\n") + 1)
                ink = MUTED if look == "muted" else self.accent if c.get("input") and "formula" not in c else INK
                self.put(row, i, v, c["type"], self.rule(c) if "formula" not in c else None, ink=ink, wrap=wrap,
                         bg=CARD if look == "muted" else WHITE, bold=look == "strong", align=self.align(c),
                         pattern=c.get("pattern"), borders=line)
            self.heights[row] = max(30, lines * 19 + 12)
        for name, how in b.get("totals", {}).items():
            i = [c["name"] for c in b["columns"]].index(name)
            c, fn = b["columns"][i], {"sum": "SUM", "average": "AVERAGE", "count": "COUNTA"}[how]
            titles = [f"{letter(i)}{b['_first'] + n + 1}" for n, r in enumerate(b["rows"]) if isinstance(r, dict) and "section" in r]
            less = f"-COUNTA({','.join(titles)})" if how == "count" and i == 0 and titles else ""      # section titles are not entries
            self.put(b["_end"], i, f"={fn}({letter(i)}{b['_first'] + 1}:{letter(i)}{b['_end']}){less}",
                     "integer" if how == "count" else c["type"], pattern=None if how == "count" else c.get("pattern"),
                     bold=True, align=self.align(c), borders={"top": ("SOLID_MEDIUM", self.accent)})
        if b.get("totals"):
            for i in range(len(b["columns"])):
                if (b["_end"], i) not in self.cells:
                    self.put(b["_end"], i, "Total" if i == 0 else None, bold=True,
                             borders={"top": ("SOLID_MEDIUM", self.accent)})
            self.heights[b["_end"]] = 32
        self.rules(b)
        for i, c in enumerate(b["columns"]):
            if "formula" in c:
                self.protect(self.range(b["_first"], b["_end"], i, i + 1), f"{c['name']} is calculated")
        if b.get("filter", True):
            grids = [x for x in self.t["blocks"] if x["type"] == "table" and x.get("filter", True) and not has_sections(x)]
            if grids and grids[0] is b:     # Sheets allows one filter per tab; sorting would scramble sections
                self.after.append({"setBasicFilter": {"filter": {
                    "range": self.range(b["_head"], b["_end"], 0, len(b["columns"]))}}})

    def view(self, b):
        self.heading(b)
        for row in range(b["_first"], b["_end"]):
            for i, c in enumerate(b["columns"]):
                v = self.resolve(b["formula"]) if row == b["_first"] and i == 0 else None
                self.put(row, i, v, c["type"], wrap=c["type"] in ("text", "longtext"), align=self.align(c),
                         pattern=c.get("pattern"))
            self.heights[row] = 30
        self.rules(b)
        self.protect(self.range(b["_first"], b["_end"], 0, len(b["columns"])), "Fills itself in; edit the source instead")

    def rules(self, b):
        first, end, width = b["_first"], b["_end"], len(b["columns"])
        for h in b.get("highlight", []):
            known(h, "when tone", f"{b['name']} highlight")
            need(h.get("tone") in TONES, f"{b['name']} highlight: tone must be one of {sorted(TONES)}")
            self.conditional(self.range(first, end, 0, width), self.resolve("=" + h["when"].lstrip("="), b, first), *TONES[h["tone"]])
        for i, c in enumerate(b["columns"]):
            col, rng = letter(i), self.range(first, end, i, i + 1)
            if c["type"] == "status":
                for value, tone in c["options"].items():
                    text = str(value).replace('"', '""')
                    self.conditional(rng, f'=${col}{first + 1}="{text}"', *TONES[tone])
            if c.get("dim_repeats") and end - first > 1:
                self.conditional(self.range(first + 1, end, i, i + 1),
                                 f'=AND(${col}{first + 2}<>"",${col}{first + 2}=${col}{first + 1})', ink=FAINT)
            if c.get("scale"):
                self.after.append({"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [rng], "gradientRule": {
                    "minpoint": {"colorStyle": color(WHITE), "type": "MIN"},
                    "maxpoint": {"colorStyle": color("#9DB8F2"), "type": "MAX"}}}}})

    def charts(self, b):
        gap, total = 12, sum(self.widths)
        width = (total - gap * (b["_per"] - 1)) // b["_per"]
        for r in range(b["_row"], b["_stop"]):
            self.heights[r] = 21
        for n, c in enumerate(b["items"]):
            line, slot = divmod(n, b["_per"])
            x, col = slot * (width + gap), 0
            while col < len(self.widths) - 1 and x >= self.widths[col]:
                x -= self.widths[col]
                col += 1
            spec, chart_id = self.chart(c), random.randrange(1, 2**31 - 1)
            self.after.append({"addChart": {"chart": {"chartId": chart_id, "spec": spec, "position": {"overlayPosition": {
                "anchorCell": {"sheetId": self.sid, "rowIndex": b["_row"] + 14 * line, "columnIndex": col},
                "offsetXPixels": int(x), "widthPixels": int(width), "heightPixels": 14 * 21 - 10}}}}})
            # Google drops series colors and labels when a chart is added; `build` sends this update afterwards.
            self.after.append({"updateChartSpec": {"chartId": chart_id, "spec": spec}})

    def chart(self, c):
        need(c["table"] in self.tables, f"chart {c['title']!r}: no table or view named {c['table']!r}")
        t, b = self.tables[c["table"]]
        need(not has_sections(b), f"chart {c['title']!r}: {c['table']} has section rows; chart a summary table instead")
        names = [x["name"] for x in b["columns"]]
        end = b["_first"] + (len(b["rows"]) if b["type"] == "table" else b["max_rows"])

        def source(name):
            need(name in names, f"chart {c['title']!r}: {c['table']} has no column {name!r}")
            i = names.index(name)
            return {"sourceRange": {"sources": [{"sheetId": self.ids[t["tab"]], "startRowIndex": b["_head"],
                    "endRowIndex": end, "startColumnIndex": i, "endColumnIndex": i + 1}]}}
        ys = c["y"] if isinstance(c["y"], list) else [c["y"]]
        spec = {"title": c["title"], "fontName": FONT, "backgroundColorStyle": color(WHITE),
                "titleTextFormat": {"fontSize": 12, "bold": True, "foregroundColorStyle": color(INK)}}
        if c["kind"] == "donut":
            need(len(ys) == 1, "a donut shows exactly one y column")
            spec["pieChart"] = {"domain": source(c["x"]), "series": source(ys[0]), "pieHole": 0.55,
                                "legendPosition": "RIGHT_LEGEND"}
            return spec
        flat, combo = c["kind"] == "bar", c["kind"] == "combo"
        need(not combo or len(ys) > 1, "a combo needs two or more y columns; the last becomes the line")
        spec["basicChart"] = {
            "chartType": {"bar": "BAR", "line": "LINE", "area": "AREA", "combo": "COMBO"}.get(c["kind"], "COLUMN"), "headerCount": 1,
            "legendPosition": "NO_LEGEND" if len(ys) == 1 else "BOTTOM_LEGEND",
            "domains": [{"domain": source(c["x"])}],
            "series": [{"series": source(y), "targetAxis": "BOTTOM_AXIS" if flat else
                        "RIGHT_AXIS" if combo and i == len(ys) - 1 else "LEFT_AXIS",
                        **({"type": "LINE" if i == len(ys) - 1 else "COLUMN"} if combo else {}),
                        "colorStyle": color(([self.accent] + SERIES)[i % 5]),
                        **({"dataLabel": {"type": "DATA", "placement": "OUTSIDE_END"}}
                           if len(ys) == 1 and c["kind"] in ("bar", "column") else {})} for i, y in enumerate(ys)]}
        if c["kind"] in ("stacked", "stacked100"):
            spec["basicChart"]["stackedType"] = "STACKED" if c["kind"] == "stacked" else "PERCENT_STACKED"
        return spec


def summary(spec):
    """Where everything will go, for a dry run."""
    return [{"tab": t["tab"], "size": f"{t['_rows']} rows x {len(t['_widths'])} columns", "width_px": sum(t["_widths"]),
             "blocks": [f"{b['type']} {b.get('name') or ''}".strip() + f": rows {b['_row'] + 1}-{b['_stop']}"
                        for b in t["blocks"]]} for t in spec["tabs"]]
