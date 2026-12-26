"""Profiles a tab's data and finds what makes it wrong or hard for a person to use.

Works on the grid returned by spreadsheets.get, so it needs no network itself.
"""
import re
from collections import Counter

from design import letter, text_px

FIELDS = ("sheets(properties,merges,conditionalFormats.ranges,charts.chartId,basicFilter.range,tables(tableId,range),"
          "data(rowData.values(userEnteredValue,effectiveValue,formattedValue,dataValidation.condition.type,"
          "effectiveFormat(wrapStrategy,numberFormat.type,textFormat(fontSize,bold))),columnMetadata.pixelSize))")
NUMBER_TEXT = re.compile(r"^[\s$€£]*-?\d[\d,]*(\.\d+)?\s*%?$")
DATE_TEXT = re.compile(r"^((mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?(\d{4}-\d\d?-\d\d?|\d\d?/\d\d?/\d{2,4}|"
                       r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d\d?,? \d{4})$", re.I)
PLACEHOLDER = {"tbd", "n/a", "na", "test", "xxx", "todo", "-", "?"}
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")


class Grid:
    def __init__(self, sheet):
        self.sheet = sheet
        data = (sheet.get("data") or [{}])[0]
        self.rows = [r.get("values", []) for r in data.get("rowData", [])]
        self.widths = [c.get("pixelSize", 100) for c in data.get("columnMetadata", [])]
        while self.rows and not any(self.text(len(self.rows) - 1, c) for c in range(len(self.rows[-1]))):
            self.rows.pop()
        self.ncols = max((c + 1 for r in range(len(self.rows)) for c in range(len(self.rows[r])) if self.text(r, c)), default=0)

    def cell(self, r, c):
        return self.rows[r][c] if r < len(self.rows) and c < len(self.rows[r]) else {}

    def text(self, r, c):
        return self.cell(r, c).get("formattedValue", "")

    def formula(self, r, c):
        return self.cell(r, c).get("userEnteredValue", {}).get("formulaValue")

    def header(self):
        """The row that names the most columns and has data under it."""
        best, score = 0, 0
        for r in range(min(15, len(self.rows))):
            n = sum(bool(self.text(r, c)) and "stringValue" in self.cell(r, c).get("userEnteredValue", {})
                    and len(self.text(r, c)) < 40 for c in range(self.ncols))
            bold = sum(self.cell(r, c).get("effectiveFormat", {}).get("textFormat", {}).get("bold", False)
                       for c in range(self.ncols) if self.text(r, c))
            n += 100 * (n > 1 and bold >= n)    # a bold row of labels is a header, not data or card captions
            if n > score and r + 1 < len(self.rows):
                best, score = r, n
        return best


def kind(grid, r, c):
    v = grid.cell(r, c).get("effectiveValue", {})
    if "boolValue" in v:
        return "boolean"
    if "numberValue" in v:
        t = grid.cell(r, c).get("effectiveFormat", {}).get("numberFormat", {}).get("type", "")
        return {"DATE": "date", "TIME": "time", "DATE_TIME": "datetime", "PERCENT": "percent"}.get(t, "number")
    return "text"


def profile(grid):
    head = grid.header()
    body = [r for r in range(head + 1, len(grid.rows)) if any(grid.text(r, c) for c in range(grid.ncols))]
    columns, series = [], {}
    for c in range(grid.ncols):
        cells = [grid.text(r, c) for r in body]
        filled = [x for x in cells if x]
        name, counts = grid.text(head, c) or f"(column {letter(c)})", Counter(filled)
        kinds = Counter(kind(grid, r, c) for r in body if grid.text(r, c))
        top = kinds.most_common(1)[0][0] if kinds else "empty"
        distinct = len(counts)
        if not filled:
            role = "empty"
        elif top == "boolean":
            role = "flag"
        elif top in ("date", "time", "datetime"):
            role = "time"
        elif top in ("number", "percent"):
            role = "metric"
        elif distinct == len(filled) and len(filled) > 2:
            role = "identifier or free text"
        elif 1 <= distinct <= max(12, len(filled) // 4):
            role = "category"
        else:
            role = "text"
        info = {"column": letter(c), "name": name, "type": top, "role": role, "blank": len(cells) - len(filled),
                "distinct": distinct}
        if len(kinds) > 1:
            info["mixed_types"] = dict(kinds)
        if role == "metric":
            nums = sorted(grid.cell(r, c)["effectiveValue"]["numberValue"] for r in body
                          if "numberValue" in grid.cell(r, c).get("effectiveValue", {}))
            info.update(min=nums[0], median=nums[len(nums) // 2], max=nums[-1], total=round(sum(nums), 4))
        else:
            info["common"] = [f"{k[:60]} x{n}" if n > 1 else k[:60] for k, n in counts.most_common(8 if role == "category" else 3)]
        columns.append(info)
        series[c] = cells
    repeats = []
    for a in columns:
        ca = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".find(a["column"])
        if ca < 0 or a["role"] != "category" or a["distinct"] < 2:
            continue
        for c in range(grid.ncols):
            if c == ca or columns[c]["distinct"] < 2 or columns[c]["distinct"] > a["distinct"]:
                continue
            pairs = {}
            for x, y in zip(series[ca], series[c]):
                if x:
                    pairs.setdefault(x, set()).add(y)
            if all(len(v) == 1 for v in pairs.values()):
                repeats.append(f"{columns[c]['name']} never varies within {a['name']}")
    return {"header_row": head + 1, "data_rows": len(body), "columns": columns, "repeated_facts": repeats}


def shape(formula, r, c):
    """The formula with relative references written as offsets, so copies compare equal."""
    def ref(m):
        if m.group(0).endswith("("):
            return m.group(0)
        col = 0
        for ch in m.group(2):
            col = col * 26 + ord(ch) - 64
        return (m.group(1) + m.group(2) if m.group(1) else f"C[{col - 1 - c}]") + \
               (m.group(3) + m.group(4) if m.group(3) else f"R[{int(m.group(4)) - 1 - r}]")
    return re.sub(r"(?<![A-Za-z])(\$?)([A-Z]{1,3})(\$?)(\d+)\b(?!\()", ref, formula)


def audit(grid):
    """Findings, worst first: 'error' is wrong, 'fix' hurts the reader, 'consider' is a judgment call."""
    found = []

    def add(level, where, problem, fix):
        found.append({"level": level, "where": where, "problem": problem, "fix": fix})

    if not grid.rows:
        return [{"level": "consider", "where": "tab", "problem": "the tab is empty", "fix": ""}]
    props = grid.sheet.get("properties", {}).get("gridProperties", {})
    p = profile(grid)
    head, n = p["header_row"] - 1, len(grid.rows)
    a1 = lambda r, c: f"{letter(c)}{r + 1}"     # noqa: E731

    errors = [f"{a1(r, c)} {grid.text(r, c)}" for r in range(n) for c in range(grid.ncols)
              if "errorValue" in grid.cell(r, c).get("effectiveValue", {})]
    if errors:
        add("error", ", ".join(errors[:12]), f"{len(errors)} formula error(s)", "repair the formula or its source")
    merged = {(r, c) for m in grid.sheet.get("merges", [])
              for r in range(m["startRowIndex"], m["endRowIndex"]) for c in range(m["startColumnIndex"], m["endColumnIndex"])}
    if any(head < r < n and c < grid.ncols for r, c in merged):
        first = min((r, c) for r, c in merged if r > head)
        add("fix", a1(*first), "merged cells inside the data", "unmerge; merges break sorting, filtering and formulas")

    for i, col in enumerate(p["columns"]):
        cells = [(r, grid.text(r, i)) for r in range(head + 1, n) if grid.text(r, i)]
        if not cells:
            if not grid.text(head, i) and i < grid.ncols - 1 and not any((r, i) in merged for r in range(n)):
                add("fix", f"column {letter(i)}", "empty spacer column", "remove it and set column widths instead")
            continue
        where = f"{letter(i)} ({col['name']})"
        plain = [(r, x) for r, x in cells if kind(grid, r, i) == "text"]
        formulas = [(r, grid.formula(r, i)) for r, _ in cells if grid.formula(r, i)]
        if len(cells) > 3 and len(cells) >= p["data_rows"] * .9 and col["distinct"] == 1 and not formulas and \
                not any("dataValidation" in grid.cell(r, i) for r, _ in cells):
            add("fix", where, f"every row repeats {cells[0][1][:50]!r}", "say it once in the title or subtitle and drop the column")
        texty = [x for _, x in plain if NUMBER_TEXT.match(x) or DATE_TEXT.match(x)]
        if len(texty) > len(cells) / 2:
            add("fix", where, f"numbers or dates stored as text, e.g. {texty[0]!r}", "store real values so they sort and calculate")
        elif col.get("mixed_types") and len(cells) > 4:
            add("consider", where, f"mixed types {col['mixed_types']}", "check the odd ones out")
        if any(x != x.strip() for _, x in plain):
            add("fix", where, "stray spaces around values", "trim them; they break matching")
        folded = {}
        for _, x in plain:
            folded.setdefault(x.strip().casefold(), set()).add(x.strip())
        clash = [sorted(v) for v in folded.values() if len(v) > 1]
        if clash:
            add("fix", where, f"same value written differently: {clash[0]}", "use one spelling")
        marks = [x for _, x in plain if EMOJI.search(x)]
        if len(marks) > 2:
            add("fix", where, f"emoji used as status, e.g. {marks[0]!r}", "use a dropdown with colored cells")
        repeats = [x for _, x in plain if x == col["name"]]
        if repeats and sum(any(grid.text(r, i) == c2["name"] for r in range(head + 1, n)) for i, c2 in enumerate(p["columns"])) > 2 \
                and i == next(j for j, c2 in enumerate(p["columns"]) if any(grid.text(r, j) == c2["name"] for r in range(head + 1, n))):
            add("fix", where, f"the header row is repeated {len(repeats)} more time(s)", "one frozen header; use section rows to group")
        if re.search(r"status|response|priority|stage|state$", col["name"], re.I) and not formulas and \
                any("userEnteredValue" in grid.cell(r, i) for r, _ in cells) and \
                not any("dataValidation" in grid.cell(r, i) for r, _ in cells):
            add("fix", where, "people type this by hand", "add a dropdown of allowed values")
        waiting = Counter(x.strip().lower() for _, x in plain if x.strip().lower() in PLACEHOLDER)
        if waiting:
            add("consider", where, f"unfinished values: {dict(waiting)}", "make open items easy to find, e.g. a count card")
        shapes = Counter(shape(f, r, i) for r, f in formulas)
        if len(formulas) >= 4 and len(shapes) > 1 and shapes.most_common(1)[0][1] >= len(formulas) * .7:
            usual = shapes.most_common(1)[0][0]
            odd = [a1(r, i) for r, f in formulas if shape(f, r, i) != usual]
            add("error", ", ".join(odd[:8]), "formula differs from the rest of its column", "make it consistent or explain why")
        buried = [a1(r, i) for r, f in formulas if re.search(r"[*/+-]\s*\d*\.\d+|\d*\.\d+\s*[*/]", re.sub(r'"[^"]*"', "", f))]
        if buried:
            add("consider", ", ".join(buried[:4]), "a rate is typed inside the formula", "put it in its own labeled cell")
        typed_over = [r for r, _ in cells if not grid.formula(r, i)]
        if len(formulas) >= 5 and 0 < len(typed_over) <= len(formulas) * .2:
            add("consider", ", ".join(a1(r, i) for r in typed_over[:8]), "typed value inside a formula column", "restore the formula")
        cut = []
        for r, x in cells + ([(head, grid.text(head, i))] if grid.text(head, i) else []):
            f, w = grid.cell(r, i).get("effectiveFormat", {}), grid.widths[i] if i < len(grid.widths) else 100
            blocked = bool(grid.text(r, i + 1)) or f.get("wrapStrategy") == "CLIP"
            if f.get("wrapStrategy") != "WRAP" and (r, i) not in merged and blocked and \
                    text_px(x, f.get("textFormat", {}).get("fontSize", 10)) * .88 > w:
                cut.append(a1(r, i))
        if cut:
            add("fix", ", ".join(cut[:8]), f"{len(cut)} cell(s) cut off", "widen the column or wrap the text")
    whole = Counter(tuple(grid.text(r, c) for c in range(grid.ncols)) for r in range(head + 1, n))
    copies = sum(k - 1 for row, k in whole.items() if k > 1 and sum(map(bool, row)) > 2)
    if copies:
        add("fix", "rows", f"{copies} row(s) are exact copies of another", "confirm, then remove the copies")
    seen = {}
    for i, col in enumerate(p["columns"]):
        key = tuple(grid.text(r, i) for r in range(head + 1, n))
        if col["distinct"] > 1 and key in seen:
            add("fix", f"{letter(i)} ({col['name']})", f"same content as column {letter(seen[key])}", "keep one")
        seen.setdefault(key, i)
    for fact in p["repeated_facts"][:6]:
        add("consider", "columns", fact, "state it once per group: a section row, or a lookup table")
    if p["data_rows"] > 15 and not props.get("frozenRowCount"):
        add("fix", "tab", "headers scroll out of view", "freeze the header row")
    if p["data_rows"] > 25 and not grid.sheet.get("basicFilter") and not grid.sheet.get("tables") and grid.ncols > 2:
        add("consider", "tab", "no filter on a long list", "add a filter, or a dropdown-driven view")
    if sum(grid.widths[:grid.ncols]) > 1500:
        add("fix", "tab", "wider than a laptop screen", "cut or move columns the reader does not need")
    order = {"error": 0, "fix": 1, "consider": 2}
    return sorted(found, key=lambda f: order[f["level"]])
