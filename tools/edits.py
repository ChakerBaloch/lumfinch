"""Common edits to an existing page, done and checked by code instead of by a model.

A plan names what to do ("space_groups"), never which cells: those are worked out here from the live page.
Every step also updates a copy of the page in memory. After applying, the page is read again and must equal
that copy, so anything lost, moved or restyled by accident is found. What cannot be done safely raises EditError.
"""
import datetime
import difflib
import json
import re
from collections import Counter

from design import letter
from review import Grid, kind

FIELDS = ("sheets(properties,merges,protectedRanges(range,warningOnly),conditionalFormats.ranges,basicFilter.range,tables(tableId,range),"
          "data(rowData.values(userEnteredValue,effectiveValue,formattedValue,userEnteredFormat,dataValidation,"
          "effectiveFormat(numberFormat.type,textFormat(bold,fontSize))),columnMetadata.pixelSize))")
MAX_CELLS = 200_000
# Columns whose values are never put in an outline.
PERSONAL = re.compile(r"name|person|people|faculty|speaker|staff|guest|client|customer|patient|mail|phone|address|birth|contact|lead|who|note", re.I)
FILLS = {"red": "#FCDCDC", "orange": "#FDE7D0", "yellow": "#FDF0C8", "green": "#DBF2E1", "blue": "#DCE8FC", "purple": "#EADFFA",
         "pink": "#FBDDEC", "gray": "#E8EBEF", "grey": "#E8EBEF", "white": "#FFFFFF", "black": "#1F2933"}
INKS = {"red": "#A61B1B", "orange": "#A34A00", "yellow": "#7A5200", "green": "#17693A", "blue": "#1D4ED8", "purple": "#6B21A8",
        "pink": "#A3195B", "gray": "#52606D", "grey": "#52606D", "white": "#FFFFFF", "black": "#1F2933"}
FORMATS = {"date": ("DATE", "mmm d, yyyy"), "time": ("TIME", "h:mm am/pm"), "currency": ("CURRENCY", "$#,##0.00"),
           "percent": ("PERCENT", "0.0%"), "number": ("NUMBER", "#,##0.##")}


class EditError(Exception):
    """This edit needs judgment, so it is not for this module."""


class Mismatch(Exception):
    """The page is not what it should be after the edit."""


class Unsure(Mismatch):
    """The change was sent, but whether the page is now right could not be found out."""


def fold(x):
    return " ".join(str(x).split()).casefold()


def clock(minutes):
    """615 -> 10:15 AM"""
    m = int(round(minutes)) % 1440
    return f"{(m // 60 + 11) % 12 + 1}:{m % 60:02d} {'AM' if m < 720 else 'PM'}"


def text_minutes(text):
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d\d))?(?::\d\d)?\s*([ap])?\.?(?:m\.?)?\s*", str(text), re.I)
    if not m or not (m[2] or m[3]) or int(m[1]) > 23:
        return None
    hour = int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0) if m[3] else int(m[1])
    return hour * 60 + int(m[2] or 0)


def text_date(text):
    for f in ("%Y-%m-%d", "%m/%d/%Y", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%m/%d/%y"):
        try:
            return datetime.datetime.strptime(str(text).strip(), f).date()
        except ValueError:
            pass
    return None


def as_minutes(x):
    n = x["e"].get("numberValue")
    if n is not None and x["k"] in ("time", "datetime"):
        return round(n % 1 * 1440)
    return text_minutes(x["t"])


def as_date(x):
    n = x["e"].get("numberValue")
    if n is not None and x["k"] in ("date", "datetime"):
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(n))
    return text_date(x["t"])


def as_number(x):
    if "numberValue" in x["e"]:
        return x["e"]["numberValue"]
    bare = re.sub(r"[$€£,\s]", "", x["t"])
    return float(bare) if re.fullmatch(r"-?\d+(\.\d+)?", bare) else None


def color(value, names):
    value = names.get(fold(value), value)
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(value)):
        raise EditError(f"unknown color {value!r}")
    return {"rgbColor": {k: int(value[i:i + 2], 16) / 255 for k, i in (("red", 1), ("green", 3), ("blue", 5))}}


def runs(numbers):
    """[1,2,3,7] -> [(1,4),(7,8)]"""
    out = []
    for n in sorted(set(numbers)):
        if out and out[-1][1] == n:
            out[-1][1] = n + 1
        else:
            out.append([n, n + 1])
    return [tuple(x) for x in out]


def count(n, thing):
    return f"{n} {thing}{'' if n == 1 else 'es' if thing.endswith('x') else 's'}"


class Page:
    """One page, in memory."""

    def __init__(self, sheet):
        self.sheet, self.props = sheet, sheet.get("properties", {})
        self.id, self.title = self.props.get("sheetId", 0), self.props.get("title", "")
        grid = Grid(sheet)
        self.head, self.ncols = grid.header(), grid.ncols
        self.rows = [[{"v": c.get("userEnteredValue"), "e": c.get("effectiveValue") or {}, "t": c.get("formattedValue", ""),
                       "f": c.get("userEnteredFormat") or {}, "d": c.get("dataValidation"), "k": kind_of(c),
                       "bold": c.get("effectiveFormat", {}).get("textFormat", {}).get("bold", False)}
                      for c in r.get("values", [])] for r in ((sheet.get("data") or [{}])[0].get("rowData") or [])]
        size = self.props.get("gridProperties", {})
        self.nrows, self.gridcols = size.get("rowCount", len(self.rows)), size.get("columnCount", self.ncols)
        self.merges = [dict(m) for m in sheet.get("merges", [])]     # our own copy: they move along with rows and columns

    def cell(self, r, c):
        while len(self.rows) <= r:
            self.rows.append([])
        while len(self.rows[r]) <= c:
            self.rows[r].append({"v": None, "e": {}, "t": "", "f": {}, "d": None, "k": "text", "bold": False})
        return self.rows[r][c]

    def shift(self, at, n, side="Row"):
        """Merged cells from `at` on move by n rows or columns."""
        for m in self.merges:
            if m[f"start{side}Index"] >= at:
                m[f"start{side}Index"] += n
                m[f"end{side}Index"] += n

    def filled(self, r):
        """Columns with something in them; an unticked box does not count."""
        return [c for c, x in enumerate(self.rows[r]) if (x["v"] or x["t"]) and x["v"] != {"boolValue": False}] if r < len(self.rows) else []

    def last(self):
        return max((r for r in range(len(self.rows)) if self.filled(r)), default=-1)

    def kind(self, r):
        full = self.filled(r)
        if not full:
            return "blank"
        if r < self.head:
            return "title"
        if r == self.head:
            return "header"
        first = self.rows[r][full[0]]
        if any(fold(self.rows[r][c]["t"]).startswith(("total", "grand total", "subtotal", "sum of")) for c in full[:2]):
            return "total"
        if len(full) == 1 and full[0] == 0 and self.ncols > 2 and first["k"] == "text" and (
                first["bold"] or any(m["startRowIndex"] <= r < m["endRowIndex"] for m in self.merges)):
            return "group"
        return "data"

    def of(self, *kinds):
        return [r for r in range(self.last() + 1) if self.kind(r) in kinds]

    def names(self):
        return [self.cell(self.head, c)["t"].strip() or f"(column {letter(c)})" for c in range(self.ncols)]

    def column(self, name):
        names = [fold(n) for n in self.names()]
        hits = [i for i, n in enumerate(names) if n == fold(name)]
        if not hits:
            close = difflib.get_close_matches(fold(name), names, 1, .8)
            hits = [i for i, n in enumerate(names) if close and n == close[0]]
        if len(hits) != 1:
            raise EditError(f"no single column called {name!r}")
        return hits[0]

    def blocks(self, by=None):
        """Row ranges that belong together: under each group heading, or with the same value in column `by`."""
        body, starts = [r for r in range(self.head + 1, self.last() + 1)], []
        if by:
            c, seen = self.column(by), None
            for r in self.of("data"):
                value = fold(self.cell(r, c)["t"])
                if value and value != seen:
                    starts.append(r)
                    seen = value
        else:
            starts = self.of("group")
        if len(starts) < 2 or not body:
            raise EditError("the page has no clear groups")
        ends = starts[1:] + [self.last() + 1]
        return [(a, max(r for r in range(a, b) if self.filled(r)) + 1) for a, b in zip(starts, ends)]

    def outline(self):
        """What a planner needs to know. Entries are left out: only headings, types and short sets of choices."""
        body, columns = self.of("data"), []
        for c, name in enumerate(self.names()):
            cells = [self.cell(r, c) for r in body]
            texts = [x["t"].strip() for x in cells if x["t"]]
            kinds = [x["k"] for x in cells if x["t"]]
            info = {"name": name, "type": max(set(kinds), key=kinds.count) if kinds else "empty"}
            listed = next((x["d"] for x in cells if x["d"] and x["d"].get("condition", {}).get("type") == "ONE_OF_LIST"), None)
            if listed:
                info["choices"] = [v.get("userEnteredValue", "") for v in listed["condition"].get("values", [])][:12]
            elif info["type"] == "text" and len(set(texts)) <= min(8, len(texts) / 2) and not PERSONAL.search(name) \
                    and not any("@" in t for t in texts):
                info["values"] = sorted(set(t[:40] for t in texts))
            if len(texts) < len(body):
                info["empty"] = len(body) - len(texts)
            columns.append(info)
        out = {"page": self.title, "header_row": self.head + 1, "last_row": self.last() + 1, "entries": len(body), "columns": columns}
        groups = self.of("group")
        if groups:
            out["group_headings"] = [self.rows[r][0]["t"][:60] for r in groups[:12]]
        return out


def kind_of(cell):
    return kind(type("One", (), {"cell": staticmethod(lambda r, c: cell)}), 0, 0)


# --- Steps ----------------------------------------------------------------

class Edit:
    """Turns steps into Google requests while keeping `page` equal to how the result should look."""

    def __init__(self, page):
        self.page, self.requests, self.facts, self.ignore, self.sorted, self.removing = page, [], [], set(), [], []
        self.replaced = {}      # cells that held something else before, by identity
        if page.nrows * page.gridcols > MAX_CELLS:
            raise EditError("the page is very large")

    def do(self, step):
        op, args = step.get("op"), step.get("args") or {}
        method = getattr(self, f"op_{op}", None)
        if not method or not isinstance(args, dict):
            raise EditError(f"no such edit: {op!r}")
        if self.sorted:
            raise EditError("sorting has to come last")
        if self.page.ncols == 0:
            raise EditError("the page is empty")
        try:
            method(**args)
        except (TypeError, KeyError, ValueError, AttributeError) as e:
            raise EditError(f"{op}: {e}")

    # helpers

    def add(self, name, **body):
        self.requests.append({name: body})

    def box(self, r0, r1, c0, c1):
        for p in self.page.sheet.get("protectedRanges", []):
            g = p.get("range", {})
            if not p.get("warningOnly") and g.get("startRowIndex", 0) < r1 and r0 < g.get("endRowIndex", 1e9) \
                    and g.get("startColumnIndex", 0) < c1 and c0 < g.get("endColumnIndex", 1e9):
                raise EditError("part of this page is protected")
        return {"sheetId": self.page.id, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}

    def span(self, dimension, a, b):
        return {"sheetId": self.page.id, "dimension": dimension, "startIndex": a, "endIndex": b}

    def movable(self):
        """Rows cannot be moved safely under lists that a formula fills in."""
        if any(x["t"] and not x["v"] for row in self.page.rows for x in row):
            raise EditError("a formula fills in part of this page")

    def select(self, rows, one=False):
        p = self.page
        if rows in ("header", "title", "data"):
            found = p.of(rows)
        elif rows == "groups":
            found = p.of("group")
        elif rows == "all":
            found = [r for r in range(p.head, p.last() + 1)]
        elif isinstance(rows, dict) and "numbers" in rows:
            found = [int(n) - 1 for n in rows["numbers"]]
        elif isinstance(rows, dict) and "where" in rows:
            conditions = rows["where"] if isinstance(rows["where"], list) else [rows["where"]]
            found = [r for r in p.of("data") if all(self.matches(r, w) for w in conditions)]
        else:
            raise EditError(f"unknown rows {rows!r}")
        if not found or min(found) < 0 or max(found) >= p.nrows:
            raise EditError(f"nothing on the page matches {json.dumps(rows, ensure_ascii=False)}")
        if one and len(found) != 1:
            raise EditError(f"{len(found)} entries match {json.dumps(rows, ensure_ascii=False)}, but one was meant")
        return found

    def matches(self, r, where):
        x = self.page.cell(r, self.page.column(where["column"]))
        tests = [k for k in where if k != "column"]
        if len(tests) != 1:
            raise EditError(f"unclear condition {where}")
        test, value = tests[0], where[tests[0]]
        if test == "empty":
            return (not x["t"].strip()) == bool(value)
        if test == "is":
            return fold(x["t"]) == fold(value) or x["e"].get("numberValue", "") == value
        if test == "contains":
            return fold(value) in fold(x["t"])
        if test in ("above", "below"):
            number = x["e"].get("numberValue")
            return number is not None and (number > float(value) if test == "above" else number < float(value))
        raise EditError(f"unknown condition {test!r}")

    def columns(self, names):
        return list(range(self.page.ncols)) if names in (None, "all") else [self.page.column(n) for n in names]

    def insert(self, at, n):
        for m in self.page.merges:
            if m["startRowIndex"] < at < m["endRowIndex"]:
                raise EditError("merged cells are in the way")
        inside = at < self.page.nrows
        self.add(*(["insertDimension"] if inside else ["appendDimension"]),
                 **({"range": self.span("ROWS", at, at + n), "inheritFromBefore": False} if inside else
                    {"sheetId": self.page.id, "dimension": "ROWS", "length": n}))
        self.add("repeatCell", range={k: v for k, v in self.box(at, at + n, 0, 1).items() if "Column" not in k}, cell={},
                 fields="userEnteredFormat,dataValidation")
        while len(self.page.rows) < at:
            self.page.rows.append([])
        self.page.rows[at:at] = [[] for _ in range(n)]
        self.page.shift(at, n)
        self.page.nrows += n

    def put(self, r, c, value):
        """Type a value as a person would, respecting the cell's list of choices."""
        text, x = str(value).strip(), self.page.cell(r, c)
        if isinstance(value, (dict, list)) or value is None or re.search(r"[\n\t\"]", text) or text.startswith("="):
            raise EditError("this value needs care")
        if (x["v"] or {}).get("formulaValue") or (x["t"] and not x["v"]):
            raise EditError("a formula works out this cell")
        text = self.as_shown(text, r, c)
        rule = (x["d"] or {}).get("condition", {})
        if rule.get("type") == "ONE_OF_LIST":
            options = {fold(v.get("userEnteredValue", "")): v.get("userEnteredValue", "") for v in rule.get("values", [])}
            if text and fold(text) not in options:
                raise EditError(f"{text!r} is not one of the choices {list(options.values())}")
            text = options.get(fold(text), text)
        elif rule.get("type") == "BOOLEAN":
            text = {"true": "TRUE", "yes": "TRUE", "false": "FALSE", "no": "FALSE"}.get(fold(text))
            if not text:
                raise EditError("this is a box to tick")
        self.replacing(x, text)
        literal = bool(text) and self.literal(text, c)
        if literal:
            self.add("updateCells", range=self.box(r, r + 1, c, c + 1), fields="userEnteredValue",
                     rows=[{"values": [{"userEnteredValue": {"stringValue": text}}]}])
        elif text:
            self.add("pasteData", coordinate={"sheetId": self.page.id, "rowIndex": r, "columnIndex": c}, data=text,
                     type="PASTE_VALUES", delimiter="\t")
        else:
            self.add("updateCells", range=self.box(r, r + 1, c, c + 1), fields="userEnteredValue")
        self.box(r, r + 1, c, c + 1)
        x.update(v={"stringValue" if literal else "typed": text} if text else None, t=text, e={})

    def replacing(self, x, text):
        if x["t"] and x["t"] != text and x["v"] != {"boolValue": False}:     # an unticked box holds nothing
            self.replaced[id(x)] = x

    def literal(self, text, c):
        """Must be stored as text: typed, it would lose its first zero (02139) or plus sign, or become a formula (+A1)."""
        if text[0] in "+-" and not re.fullmatch(r"[+-]\s*[$€£]?\s*[\d.,]+\s*%?", text):
            return True
        if text[0] != "+" and not re.fullmatch(r"0\d+", text):
            return False
        cells = [self.page.cell(r, c) for r in self.page.of("data")]
        numbers = [x["t"] for x in cells if x["k"] in ("number", "percent")]
        if text[0] == "+":
            return not numbers          # +5 is a number among numbers, otherwise perhaps a phone number
        return not any(re.fullmatch(r"0\d+", t) for t in numbers)      # unless a number format shows the zeros

    def as_shown(self, text, r, c):
        """Sheets stores 9:45 AM as 0.40625. Typing that number would show it as such, so it is turned back into a time or date."""
        if not re.fullmatch(r"\d+(\.\d+)?", text):
            return text
        kind = self.page.cell(r, c)["k"]
        if not self.page.cell(r, c)["t"]:       # an empty cell goes by the rest of its column
            kinds = [self.page.cell(i, c)["k"] for i in self.page.of("data") if self.page.cell(i, c)["t"]]
            kind = max(set(kinds), key=kinds.count) if kinds else kind
        n = float(text)
        if kind == "time" and n < 1:
            return clock(n * 1440)
        if kind == "date" and n.is_integer() and 20_000 < n < 80_000:
            return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(n))).isoformat()
        if kind in ("time", "date", "datetime"):
            raise EditError(f"{text} is not a {kind}; write it the way it is shown")
        return text

    # rows

    def op_space_groups(self, rows=1, by=None):
        p, want, added = self.page, int(rows), 0
        if not 1 <= want <= 5:
            raise EditError("an unusual number of rows")
        self.movable()
        blocks = p.blocks(by)
        for start, end in reversed(blocks):
            gap = 0
            while end + gap < p.nrows and p.kind(end + gap) == "blank" and gap < want:
                gap += 1
            if gap < want and not (end == p.last() + 1 and end >= p.nrows):
                self.insert(end, want - gap)
                added += want - gap
        self.facts.append(f"added {count(added, 'blank row')}, so all {len(blocks)} groups have space after them" if added
                          else f"all {len(blocks)} groups already had space after them")

    def op_insert_rows(self, row, count=1, side="below"):
        n, r = int(count), int(row)
        if not (1 <= n <= 50 and 1 <= r <= self.page.nrows) or side not in ("below", "above"):
            raise EditError("unusual rows")
        self.movable()
        self.insert(r if side == "below" else r - 1, n)
        self.facts.append(f"added {n} blank row{'s' * (n > 1)} {side} row {r}")

    def op_remove_blank_rows(self):
        self.movable()
        blank = [r for r in range(self.page.head + 1, self.page.last()) if self.page.kind(r) == "blank"]
        self.drop(blank)
        self.facts.append(f"removed {count(len(blank), 'blank row')}" if blank else "there were no blank rows to remove")

    def op_delete_rows(self, rows, one=False):
        self.movable()
        found = [r for r in self.select(rows, one)]
        if any(self.page.kind(r) not in ("data", "blank") for r in found):
            raise EditError("that would remove a heading")
        self.removing += [" · ".join(self.page.rows[r][c]["t"] for c in self.page.filled(r)[:4]) for r in found if self.page.filled(r)]
        self.drop(found)
        self.facts.append(f"removed {len(found)} {'entry' if len(found) == 1 else 'entries'}")

    def drop(self, rows):
        for a, b in reversed(runs(rows)):
            if any(m["startRowIndex"] < b and a < m["endRowIndex"] for m in self.page.merges):
                raise EditError("merged cells are in the way")
            self.box(a, b, 0, self.page.ncols)
            self.add("deleteDimension", range=self.span("ROWS", a, b))
            del self.page.rows[a:b]
            self.page.shift(b, a - b)
            self.page.nrows -= b - a

    def op_move_row(self, row, before):
        """Move one row so that it comes just before the row that is now number `before`."""
        p, a, b = self.page, int(row) - 1, int(before) - 1
        self.movable()
        if not (p.head < a <= p.last() and p.head < b <= p.last() + 1):
            raise EditError("rows can only be moved within the list")
        if any(m["startRowIndex"] <= max(a, b) and min(a, b) < m["endRowIndex"] for m in p.merges):
            raise EditError("merged cells are in the way")
        if b in (a, a + 1):
            return
        self.box(min(a, b), max(a, b) + 1, 0, p.ncols)
        self.add("moveDimension", source=self.span("ROWS", a, a + 1), destinationIndex=b)
        p.cell(max(a, b - 1), 0)
        moved = p.rows.pop(a)
        p.rows.insert(b - 1 if b > a else b, moved)
        self.facts.append("moved 1 row")

    def op_set_cell(self, row, column, value, formula=False):
        r, c = int(row) - 1, self.page.column(column)
        if not self.page.head < r < self.page.nrows:
            raise EditError("that row is outside the list")
        if formula:
            text, x = str(value).strip(), self.page.cell(r, c)
            if not re.fullmatch(r"=[^\n\t]+", text) or x["t"] and not x["v"]:
                raise EditError("this formula cannot go there")
            self.add("updateCells", range=self.box(r, r + 1, c, c + 1), fields="userEnteredValue",
                     rows=[{"values": [{"userEnteredValue": {"formulaValue": text}}]}])
            self.replacing(x, text)
            x.update(v={"formulaValue": text}, t="(worked out)", e={})
        else:
            self.put(r, c, value)
        self.facts.append(f"changed {self.page.names()[c]} in 1 row")

    def op_add_entry(self, values, group=None, after=None):
        p = self.page
        self.movable()
        if p.of("total") and (after is None or int(after) - 1 not in p.of("data") or int(after) not in p.of("data")):
            raise EditError("a total has to include the new entry")
        rows = p.of("data")
        if after is not None and rows:      # styled like the nearest entry
            at = int(after)
            if not p.head < at <= p.last() + 1:
                raise EditError("that place is outside the list")
            return self.new_entry(min(rows, key=lambda r: abs(r - at + .5)), at, values)
        if group:
            hits = [(a, b) for a, b in p.blocks() if fold(group) in fold(p.rows[a][0]["t"])]
            rows = [r for a, b in hits for r in rows if a < r < b] if len(hits) == 1 else []
        if not rows:
            raise EditError("no place found for the new entry")
        self.new_entry(rows[-1], rows[-1] + 1, values)

    def new_entry(self, above, at, values):
        """A new row at `at`, styled like the entry in row `above`."""
        p = self.page
        given = {p.column(k): v for k, v in values.items() if v not in (None, "")}
        if not given:
            raise EditError("nothing to add")
        self.insert(at, 1)
        above += above >= at
        source, target = self.box(above, above + 1, 0, p.ncols), self.box(at, at + 1, 0, p.ncols)
        for paste in ("PASTE_FORMAT", "PASTE_DATA_VALIDATION"):
            self.add("copyPaste", source=source, destination=target, pasteType=paste, pasteOrientation="NORMAL")
        for c in range(p.ncols):
            old, new = p.cell(above, c), p.cell(at, c)
            new.update(f=old["f"], d=old["d"], k=old["k"])
            if (old["v"] or {}).get("formulaValue") and c not in given:
                self.add("copyPaste", source=self.box(above, above + 1, c, c + 1), destination=self.box(at, at + 1, c, c + 1),
                         pasteType="PASTE_FORMULA", pasteOrientation="NORMAL")
                new.update(v=old["v"], t="formula")
        for c, v in given.items():
            self.put(at, c, v)
        empty = [p.names()[c] for c in range(p.ncols) if not p.cell(at, c)["v"] and p.cell(at, c)["k"] != "boolean"]
        self.facts.append("added the new entry" + (f"; still empty: {', '.join(empty)}" if empty else ""))

    # values

    def op_set_values(self, rows, column, value, one=False):
        c, found = self.page.column(column), self.select(rows, one)
        for r in found:
            self.put(r, c, value)
        self.facts.append(f"set {self.page.names()[c]} to “{value}” for {len(found)} {'entry' if len(found) == 1 else 'entries'}")

    def op_replace_text(self, find, replace, columns=None):
        if not str(find).strip():
            raise EditError("nothing to look for")
        pattern, done = re.compile(re.escape(str(find)), re.I), 0
        for r in self.page.of("data", "group"):
            for c in self.columns(columns):
                x = self.page.cell(r, c)
                if pattern.search(x["t"]):
                    if "stringValue" not in (x["v"] or {}):
                        raise EditError("the text is part of a number, a date or a formula")
                    self.put(r, c, pattern.sub(lambda _: str(replace), x["v"]["stringValue"]))
                    done += 1
        if not done or done > 300:
            raise EditError(f"{done} places contain {find!r}")
        self.facts.append(f"replaced “{find}” with “{replace}” in {count(done, 'place')}")

    # columns and page

    def op_add_column(self, name, after=None):
        p = self.page
        at = p.column(after) + 1 if after else p.ncols
        if fold(name) in map(fold, p.names()):
            raise EditError("that column already exists")
        if any(m["startColumnIndex"] < at < m["endColumnIndex"] for m in p.merges):
            raise EditError("merged cells are in the way")
        self.movable()
        self.add("insertDimension", range=self.span("COLUMNS", at, at + 1), inheritFromBefore=True)
        for row in p.rows:
            if len(row) >= at:
                row.insert(at, {"v": None, "e": {}, "t": "", "f": {}, "d": None, "k": "text", "bold": False, "free": True})
        p.ncols, p.gridcols = p.ncols + 1, p.gridcols + 1
        p.shift(at, 1, "Column")
        self.add("setDataValidation", range=self.box(p.head, p.nrows, at, at + 1))
        self.put(p.head, at, name)
        self.facts.append(f"added a “{name}” column")

    def op_rename_column(self, column, name):
        c = self.page.column(column)
        old = self.page.names()[c]
        self.put(self.page.head, c, name)
        self.facts.append(f"renamed “{old}” to “{name}”")

    def op_hide_columns(self, columns, hidden=True):
        found = self.columns(columns)
        if hidden and len(found) >= self.page.ncols:
            raise EditError("that would hide everything")
        for a, b in runs(found):
            self.add("updateDimensionProperties", range=self.span("COLUMNS", a, b), properties={"hiddenByUser": bool(hidden)},
                     fields="hiddenByUser")
        self.facts.append(f"{'hid' if hidden else 'showed'} {', '.join(self.page.names()[c] for c in found)}")

    def op_width(self, columns="all", size="fit"):
        for a, b in runs(self.columns(columns)):
            if size == "fit":
                self.add("autoResizeDimensions", dimensions=self.span("COLUMNS", a, b))
            else:
                self.add("updateDimensionProperties", range=self.span("COLUMNS", a, b),
                         properties={"pixelSize": max(30, min(600, int(size)))}, fields="pixelSize")
        self.facts.append("changed the column widths")

    def op_freeze_header(self, on=True):
        self.add("updateSheetProperties", properties={"sheetId": self.page.id, "gridProperties": {
            "frozenRowCount": self.page.head + 1 if on else 0}}, fields="gridProperties.frozenRowCount")
        self.facts.append("the headings now stay in view when you scroll" if on else "the headings now scroll with the page")

    def op_filter(self, on=True):
        if self.page.sheet.get("tables"):
            raise EditError("the page uses a table")
        if on:
            self.add("setBasicFilter", filter={"range": self.box(self.page.head, self.page.last() + 1, 0, self.page.ncols)})
        else:
            self.add("clearBasicFilter", sheetId=self.page.id)
        self.facts.append("added filter buttons to the headings" if on else "removed the filter")

    def op_rename_page(self, name):
        if not str(name).strip():
            raise EditError("the name is empty")
        self.add("updateSheetProperties", properties={"sheetId": self.page.id, "title": name}, fields="title")
        self.facts.append(f"renamed the page to “{name}”")
        self.page.title = name

    def op_sort(self, by, descending=False, first=None):
        p = self.page
        self.movable()
        keys = [p.column(c) for c in ([by] if isinstance(by, str) else by)]
        for r in p.of("data"):
            for x in p.rows[r]:
                refs = re.findall(r"\$?[A-Z]{1,3}\$?(\d+)", (x["v"] or {}).get("formulaValue", ""))
                if any(int(n) != r + 1 for n in refs):
                    raise EditError("formulas depend on the order")
        parts = runs(p.of("data"))
        for a, b in parts if first else []:     # sorting must really put that value on top
            values = [fold(p.cell(r, keys[0])["t"]) for r in range(a, b) if p.cell(r, keys[0])["t"]]
            if fold(first) in values and (max if descending else min)(values) != fold(first):
                raise EditError(f"sorting would not put {first} first")
        if any(m["startRowIndex"] < b and a < m["endRowIndex"] for m in p.merges for a, b in parts):
            raise EditError("merged cells are in the way")
        for a, b in parts:
            self.add("sortRange", range=self.box(a, b, 0, p.ncols),
                     sortSpecs=[{"dimensionIndex": c, "sortOrder": "DESCENDING" if descending else "ASCENDING"} for c in keys])
            self.sorted.append((a, b))
        self.facts.append(f"sorted by {', '.join(p.names()[c] for c in keys)}" + (" within each group" if len(parts) > 1 else ""))

    # looks

    def paint(self, rows, columns, wanted):
        """`wanted` maps a path in the cell's format to its value."""
        wanted = {path: v for path, v in wanted.items() if v is not None}
        if not wanted:
            raise EditError("no look was given")
        body = {}
        for path, v in wanted.items():
            at = body
            for key in path[:-1]:
                at = at.setdefault(key, {})
            at[path[-1]] = v
        for a, b in runs(rows):
            for c, d in runs(columns):
                self.add("repeatCell", range=self.box(a, b, c, d), cell={"userEnteredFormat": body},
                         fields=",".join("userEnteredFormat." + ".".join(p) for p in wanted))
        for r in rows:
            for c in columns:
                self.page.cell(r, c).setdefault("want", {}).update(wanted)

    def op_style(self, rows="data", columns=None, bold=None, italic=None, underline=None, strike=None, size=None, text_color=None,
                 fill=None, align=None, wrap=None):
        found = self.select(rows)
        if align and align not in ("left", "center", "right"):
            raise EditError(f"unknown alignment {align!r}")
        self.paint(found, self.columns(columns), {
            ("textFormat", "bold"): bold, ("textFormat", "italic"): italic, ("textFormat", "underline"): underline,
            ("textFormat", "strikethrough"): strike, ("textFormat", "fontSize"): size and max(8, min(36, int(size))),
            ("textFormat", "foregroundColorStyle"): text_color and color(text_color, INKS),
            ("backgroundColorStyle",): fill and color(fill, FILLS), ("horizontalAlignment",): align and align.upper(),
            ("wrapStrategy",): None if wrap is None else "WRAP" if wrap else "OVERFLOW_CELL"})
        what = {"header": "the headings", "groups": "the group headings", "title": "the title", "data": "all entries",
                "all": "the whole table"}.get(rows if isinstance(rows, str) else "", count(len(found), "row"))
        self.facts.append(f"changed the look of {what}")

    def op_number_format(self, columns, kind):
        found, body = self.columns(columns), self.page.of("data", "total")
        for c in found:
            if any("numberValue" not in self.page.cell(r, c)["e"] for r in body if self.page.cell(r, c)["t"]):
                raise EditError("some of these values are typed as text")
        name, pattern = FORMATS[kind]
        self.paint(body, found, {("numberFormat",): {"type": name, "pattern": pattern}})
        self.facts.append(f"now shown as {kind}: {', '.join(self.page.names()[c] for c in found)}")

    def op_borders(self, on=True):
        line = {"style": "SOLID", "colorStyle": color("#CBD2D9", {})} if on else {"style": "NONE"}
        self.add("updateBorders", range=self.box(self.page.head, self.page.last() + 1, 0, self.page.ncols),
                 **{side: line for side in ("top", "bottom", "left", "right", "innerHorizontal", "innerVertical")})
        self.ignore.add("borders")
        self.facts.append("added lines around every cell" if on else "removed the lines")

    def op_highlight(self, where, fill, columns=None):
        c, body = self.page.column(where["column"]), self.page.of("data")
        found = [r for r in body if self.matches(r, where)]
        first, test = f"${letter(c)}{body[0] + 1}", next(k for k in where if k != "column")
        value = str(where[test]).replace('"', '""')
        if test in ("above", "below"):
            try:
                value = f"{float(where[test]):.15g}"
            except (TypeError, ValueError):
                raise EditError(f"{where[test]!r} is not a number")
            if not re.fullmatch(r"-?[\d.]+(e[+-]?\d+)?", value):
                raise EditError(f"{where[test]!r} is not a number")
        formula = {"is": f'={first}="{value}"' if not isinstance(where[test], (int, float)) else f"={first}={where[test]}",
                   "contains": f'=ISNUMBER(SEARCH("{value}",{first}))', "empty": f'={first}=""' if where[test] else f'={first}<>""',
                   "above": f"=AND(ISNUMBER({first}),{first}>{value})", "below": f"=AND(ISNUMBER({first}),{first}<{value})"}[test]
        self.add("addConditionalFormatRule", index=0, rule={
            "ranges": [self.box(body[0], body[-1] + 1, a, b) for a, b in runs(self.columns(columns))],
            "booleanRule": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]},
                            "format": {"backgroundColorStyle": color(fill, FILLS)}}})
        self.facts.append(f"matching entries are now colored ({len(found)} right now), and this updates by itself")

    def op_dropdown(self, column, options):
        c, body = self.page.column(column), self.page.of("data")
        allowed = {fold(o) for o in options}
        if not 2 <= len(allowed) <= 40 or any(self.page.cell(r, c)["t"] and fold(self.page.cell(r, c)["t"]) not in allowed for r in body):
            raise EditError("what is there now does not fit these choices")
        self.rule(c, body, {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": str(o)} for o in options]},
                            "strict": True, "showCustomUi": True})
        self.facts.append(f"{self.page.names()[c]} now has a list to choose from")

    def op_checkboxes(self, column):
        c, body = self.page.column(column), self.page.of("data")
        if any(self.page.cell(r, c)["t"] and self.page.cell(r, c)["k"] != "boolean" for r in body):
            raise EditError("the column has other things in it")
        self.rule(c, body, {"condition": {"type": "BOOLEAN"}, "strict": True, "showCustomUi": True})
        self.facts.append(f"{self.page.names()[c]} now has boxes to tick")

    def rule(self, c, rows, rule):
        for a, b in runs(rows):
            self.add("setDataValidation", range=self.box(a, b, c, c + 1), rule=rule)
        for r in rows:
            self.page.cell(r, c)["d"] = rule


OPS = sorted(m[3:] for m in dir(Edit) if m.startswith("op_"))


# --- Checking -------------------------------------------------------------

def value(x):
    v = x["v"] or {}
    if "formulaValue" in v:
        return "formula"
    if "numberValue" in v:
        return round(v["numberValue"], 9)
    return v.get("stringValue") or v.get("boolValue") or v.get("typed") or None      # unticked equals empty


def typed_ok(text, x):
    if fold(x["t"]) == fold(text) or fold((x["v"] or {}).get("stringValue", "")) == fold(text):
        return True
    number = x["e"].get("numberValue")
    if x["k"] in ("time", "date", "datetime"):
        minutes, day = text_minutes(text), text_date(text)
        return minutes is not None and as_minutes(x) == minutes or day is not None and as_date(x) == day
    if re.match(r"\s*0\d", text):      # 02139 kept as 2139 is not what was typed
        return False
    bare = re.sub(r"[$€£,%\s]", "", text)
    try:
        return number is not None and (abs(number - float(bare)) < 1e-9 or abs(number * 100 - float(bare)) < 1e-6)
    except ValueError:
        return False


def trim(fmt, paths):
    """The format without `paths`, their older twin fields, and what is empty."""
    out = {}
    for k, v in fmt.items():
        if any(p == (k,) or (len(p) == 1 and p[0] == k + "Style") for p in paths):
            continue
        if isinstance(v, dict):
            v = trim(v, [p[1:] for p in paths if len(p) > 1 and p[0] == k])
        if v not in ({}, None, False, ""):
            out[k] = v
    return out


def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return all(same(a.get(k, 0), b.get(k, 0)) for k in {**a, **b})
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < .005
    return (a or 0) == (b or 0)


def agree(x, y):
    typed = (x["v"] or {}).get("typed")
    return typed_ok(typed, y) if typed else value(x) == value(y)


def same_rows(want, after, a, b):
    """Whether rows a to b hold the same entries, in any order."""
    blank = {"v": None, "e": {}, "t": "", "k": "text"}

    def key(row):
        out = [value(x) for x in row]
        while out and out[-1] is None:
            out.pop()
        return tuple(out)
    old, new = ([p.rows[r] if r < len(p.rows) else [] for r in range(a, b)] for p in (want, after))
    typed = [row for row in old if any("typed" in (x["v"] or {}) for x in row)]
    left = Counter(key(row) for row in old if not any("typed" in (x["v"] or {}) for x in row))
    rest = []       # what the entries that were just typed have to be found in; Google may show those differently
    for row in new:
        if left[key(row)] > 0:
            left[key(row)] -= 1
        else:
            rest.append(row)
    for row in typed:
        hit = next((i for i, other in enumerate(rest) if all(
            agree(row[c] if c < len(row) else blank, other[c] if c < len(other) else blank) for c in range(max(len(row), len(other))))), None)
        if hit is None:
            return False
        del rest[hit]
    return not rest and not any(left.values())


def differences(edit, after):
    """Everything on the page that is not as planned, at most a few examples."""
    want, found, blank = edit.page, [], {"v": None, "e": {}, "t": "", "f": {}, "d": None, "k": "text"}
    if after.title != want.title:
        found.append("the page name")
    loose = {r for a, b in edit.sorted for r in range(a, b)}
    for a, b in edit.sorted:
        if not same_rows(want, after, a, b):
            found.append(f"rows {a + 1}-{b} do not hold the same entries as before")
    ignore = [(k,) for k in edit.ignore]
    for r in range(max(len(want.rows), len(after.rows))):
        if r in loose:
            continue
        w, g = want.rows[r] if r < len(want.rows) else [], after.rows[r] if r < len(after.rows) else []
        for c in range(max(len(w), len(g))):
            x, y = w[c] if c < len(w) else blank, g[c] if c < len(g) else blank
            where, typed = f"{letter(c)}{r + 1}", (x["v"] or {}).get("typed")
            if not agree(x, y):
                found.append(f"{where}: contents")
            if "errorValue" in y["e"] and "errorValue" not in x["e"]:
                found.append(f"{where}: a new error")
            if x.get("free"):
                continue
            paths = list(x.get("want", {})) + ignore + ([("numberFormat",)] if typed else [])
            if not same(trim(x["f"], paths), trim(y["f"], paths)):
                found.append(f"{where}: look")
            for path, v in x.get("want", {}).items():
                got = y["f"]
                for key in path:
                    got = (got or {}).get(key)
                if not same(v, got):
                    found.append(f"{where}: {'.'.join(path)} was not applied")
            if (x["d"] or {}).get("condition") != (y["d"] or {}).get("condition"):
                found.append(f"{where}: choices")
            if len(found) > 8:
                return found
    return found


def compile_plan(page, steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise EditError("no steps, or too many")
    edit = Edit(page)
    for step in steps:
        edit.do(step)
    return within_page(edit)


def within_page(edit):
    # Contract: nothing outside this page, whatever the steps were.
    for request in edit.requests:
        if set(re.findall(r'"sheetId": (\d+)', json.dumps(request))) != {str(edit.page.id)}:
            raise EditError("an edit would leave its page")
    return edit


def errors_elsewhere(sheet, skip):
    return {(s["properties"]["title"], r, c) for s in sheet.call("GET", params={
        "fields": "sheets(properties(title,sheetId),data.rowData.values.effectiveValue.errorValue.type)", "includeGridData": "true"})["sheets"]
        if s["properties"].get("sheetId") != skip for d in s.get("data", []) for r, row in enumerate(d.get("rowData", []))
        for c, x in enumerate(row.get("values", [])) if x.get("effectiveValue")}


def run(sheet, title, steps, confirm=lambda lines: False):
    """Do the steps on the live page and prove the result. None if the person says no to a removal."""
    return apply(sheet, compile_plan(Page(sheet.page(title)), steps), confirm)


def apply(sheet, edit, confirm):
    entries = len(edit.page.of("data"))
    if edit.removing and not confirm(edit.removing):
        return None
    if edit.requests:
        risky = any(k in r for r in edit.requests for k in ("deleteDimension", "sortRange"))
        before = errors_elsewhere(sheet, edit.page.id) if risky else set()
        try:
            sheet.call("POST", ":batchUpdate", json={"requests": edit.requests})
        except Exception as e:
            if getattr(e, "refused", False):        # Google said no, so nothing was changed
                raise
            raise Unsure(f"the change was sent, but no clear answer came back ({e}); it may already be in place") from e
        try:
            problems = differences(edit, Page(sheet.page(edit.page.title)))
            if risky and errors_elsewhere(sheet, edit.page.id) - before:
                problems.append("a formula on another page stopped working")
        except Exception as e:
            raise Unsure(f"the change was made, but the page could not be read again to check it ({e})") from e
        if problems:
            raise Mismatch("; ".join(problems))
    return {"page": edit.page.title, "done": edit.facts, "entries": entries, "requests": len(edit.requests), "checked": True}
