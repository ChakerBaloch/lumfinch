"""What a page holds and how its parts relate, worked out by code from the live page. No model, no network."""
import hashlib
import re

import edits
from design import letter, text_px
from edits import PERSONAL, fold

STATUS = re.compile(r"status|state$|stage|progress|response|priority|severity|condition|outcome|result$|paid|approved|done|complete", re.I)
CONTACT = re.compile(r"mail|phone|mobile|address|contact|website|url", re.I)
NOTE = re.compile(r"note|comment|remark|detail|description|reason", re.I)
CODE = re.compile(r"\b(id|no|nr|number|code|ref|reference|sku|ticket|invoice|order)\b\.?$|#", re.I)
# Functions that find a column or row by its position, so that moving one would break them.
POSITIONAL = re.compile(r"\b(VLOOKUP|HLOOKUP|INDEX|OFFSET|INDIRECT|CHOOSECOLS|QUERY|COLUMN)\s*\(", re.I)


def key(x):
    """Sorts a cell by what it means: numbers, dates and times by value, text alphabetically, empty ones last."""
    n = x["e"].get("numberValue")
    if n is not None:
        return 0, n, ""
    if not x["t"].strip():
        return 2, 0, ""
    for read in (edits.as_date, edits.as_minutes):
        v = read(x)
        if v is not None:
            return 0, v.toordinal() if hasattr(v, "toordinal") else v, ""
    return 1, 0, fold(x["t"])


def role_of(name, kind, texts, distinct, rows, listed):
    """A first guess, which the model may correct."""
    lengths = sorted(map(len, texts)) or [0]
    if not texts:
        return "empty"
    if kind == "boolean":
        return "flag"
    if kind in ("date", "time", "datetime"):
        return "time"
    if CONTACT.search(name) or sum("@" in t for t in texts) > len(texts) / 2:
        return "contact"
    if CODE.search(name) and distinct > rows * .8:
        return "code"
    if kind in ("number", "percent"):
        return "measure"
    if NOTE.search(name) or lengths[len(lengths) // 2] > 60:
        return "note"
    if (listed or STATUS.search(name)) and distinct <= 10:
        return "status"
    if 2 <= distinct <= max(3, min(15, rows * .5)):
        return "category"
    return "label"


def references(title, formulas):
    """Formulas on other pages that read this one: {page: [formulas]}."""
    quoted = "'" + title.replace("'", "''") + "'!"
    bare = re.compile(r"(?<![\w'])" + re.escape(title) + "!", re.I) if re.fullmatch(r"\w+", title) else None
    out = {}
    for page, rows in formulas.items():
        hits = [v for r in rows for v in r if isinstance(v, str) and v.startswith("=")
                and (quoted.casefold() in v.casefold() or bare and bare.search(v))]
        if hits and page != title:
            out[page] = hits
    return out


def mark(values):
    """Recognizes a column by its values later on, without keeping them."""
    return sorted({hashlib.sha256(fold(v).encode()).hexdigest()[:10] for v in values if v})[:60]


def analyze(raw, formulas=None):
    page = edits.Page(raw)
    body, head = page.of("data"), page.head
    rows = len(body)
    meta = ((raw.get("data") or [{}])[0].get("columnMetadata") or [])
    own = [(r, c, x["v"]["formulaValue"]) for r, row in enumerate(page.rows) for c, x in enumerate(row) if "formulaValue" in (x["v"] or {})]
    columns = []
    for c, name in enumerate(page.names()):
        cells = [page.cell(r, c) for r in body]
        texts = [x["t"].strip() for x in cells if x["t"].strip()]
        kinds = [x["k"] for x in cells if x["t"].strip()]
        kind = max(set(kinds), key=kinds.count) if kinds else "empty"
        listed = any(x["d"] and x["d"].get("condition", {}).get("type", "").startswith("ONE_OF") for x in cells)
        distinct = len({fold(t) for t in texts})
        need = sorted(text_px(t) for t in texts) or [0]
        columns.append({
            "name": name, "index": c, "type": kind, "filled": len(texts), "distinct": distinct, "listed": listed,
            "role": role_of(name, kind, texts, distinct, rows, listed), "personal": bool(PERSONAL.search(name)) or any("@" in t for t in texts),
            "plain_number": kind == "number" and all("numberFormat" not in x["f"] for x in cells), "decimals": any(x["e"].get("numberValue", 0) % 1 for x in cells),
            "largest": max((abs(x["e"].get("numberValue", 0)) for x in cells), default=0),
            "constant": rows > 2 and distinct == 1 and len(texts) == rows, "formula": any(cc == c and r in body for r, cc, _ in own),
            "typical_px": round(need[int(len(need) * .9) if len(need) > 1 else 0]), "longest_px": round(need[-1]),
            "word_px": round(max((text_px(w) for w in name.split()), default=0)),
            "width": meta[c].get("pixelSize", 100) if c < len(meta) else 100, "hidden": bool(c < len(meta) and meta[c].get("hiddenByUser")),
            "marks": mark(texts)})
    series = {c["name"]: [fold(page.cell(r, c["index"])["t"]) for r in body] for c in columns}
    follows = {}        # A -> columns whose value is settled by A
    for a in columns:
        if not (2 <= a["distinct"] < rows * .8 and a["filled"] >= rows * .5):
            continue
        for b in columns:
            if a is b or not b["filled"]:
                continue
            pairs = {}
            for x, y in zip(series[a["name"]], series[b["name"]]):
                pairs.setdefault(x, set()).add(y)
            if all(len(v) == 1 for v in pairs.values()) and pairs.get("", {""}) == {""}:
                follows.setdefault(a["name"], []).append(b["name"])
    same = [[a["name"], b["name"]] for i, a in enumerate(columns) for b in columns[i + 1:]
            if a["distinct"] > 1 and series[a["name"]] == series[b["name"]]]
    used = references(page.title, formulas or {})
    last = page.last()
    between = [r for r in range(head + 1, last + 1) if page.kind(r) == "blank"]
    totals = page.of("total")
    # References to single rows of the list would follow the cell, not the entry, when entries are put in another order.
    fixed = any(len(set(re.findall(r"\$?[A-Z]{1,3}\$?(\d+)", f))) for r, c, f in own if r in body
                for n in re.findall(r"\$?[A-Z]{1,3}\$?(\d+)", f) if int(n) != r + 1)
    single = any(re.search(r"!\$?[A-Z]{1,3}\$?\d+(?![:\d])", re.sub(r"\$?[A-Z]{1,3}\$?\d*:\$?[A-Z]{1,3}\$?\d*", ":", f)) for v in used.values() for f in v)
    cannot = {}
    if any(x["t"] and not x["v"] for row in page.rows for x in row):
        cannot["rows"] = cannot["columns"] = "a formula fills in part of this page"
    if any(m["startRowIndex"] <= last and m["endRowIndex"] > head for m in page.merges):
        cannot["rows"] = cannot["columns"] = "cells inside the list are merged"
    if raw.get("protectedRanges") and any(not p.get("warningOnly") for p in raw["protectedRanges"]):
        cannot["rows"] = cannot["columns"] = "part of the page is protected"
    if raw.get("tables"):
        cannot["rows"] = cannot["columns"] = "the list is a Google table"
    if totals and totals != list(range(last - len(totals) + 1, last + 1)):
        cannot["rows"] = "totals stand between the entries"
    if fixed or single:
        cannot.setdefault("order", "formulas refer to single rows")
    if any(POSITIONAL.search(f) for v in used.values() for f in v) or any(POSITIONAL.search(f) for *_, f in own):
        cannot.setdefault("columns", "formulas count columns by position")
    if raw.get("basicFilter"):
        cannot.setdefault("headings", "the list has a filter, and sorting would scramble headings")
    unclear = rows < 2 or page.ncols < 2 or sum(n.startswith("(column ") for n in page.names()) > page.ncols / 3
    return {"page": page.title, "id": page.id, "entries": rows, "header_row": head + 1, "columns": columns, "settles": follows, "same": same,
            # Titles and headings that are alone in their row can go along when another column becomes the first.
            "loose_titles": (all(page.filled(r) in ([], [0]) for r in [*range(head), *page.of("group")]) or page.gridcols >= 2 * page.ncols
                             and all(page.filled(r) == [0] for r in page.of("group"))) and not page.merges,
            "groups": [page.rows[r][0]["t"] for r in page.of("group")], "blank_rows": len(between), "totals": len(totals),
            "above": [page.rows[r][page.filled(r)[0]]["t"] for r in range(head) if page.filled(r)],
            "used_by": {k: len(v) for k, v in used.items()}, "cannot": cannot, "unclear": unclear,
            "frozen": raw.get("properties", {}).get("gridProperties", {}).get("frozenRowCount", 0), "filter": bool(raw.get("basicFilter")),
            "colored": [[g.get("startColumnIndex", 0), g.get("endColumnIndex", 999)] for f in raw.get("conditionalFormats", []) for g in f.get("ranges", [])]}


def tell(facts, page):
    """What the model gets to read: structure, types and short lists of values. Personal values are only described."""
    body, out = page.of("data"), []
    for c in facts["columns"]:
        values = [page.cell(r, c["index"])["t"].strip() for r in body]
        filled = [v for v in values if v]
        info = {"name": c["name"], "type": c["type"], "seems": c["role"], "different": c["distinct"]}
        if len(filled) < len(values):
            info["empty"] = len(values) - len(filled)
        if c["personal"]:
            info["values"] = "personal, not shown"
        elif filled:
            each = list(dict.fromkeys(v[:50] for v in filled))
            info["values"] = each if len(each) <= 12 and c["role"] in ("status", "category", "flag") else each[:3] + ["..."]
        for flag in ("formula", "constant", "hidden", "listed"):
            if c[flag]:
                info[flag] = True
        out.append(info)
    said = {"page": facts["page"], "entries": facts["entries"], "columns": out}
    for k in ("groups", "above", "settles", "same", "used_by", "cannot"):
        if facts[k]:
            said[k] = facts[k][:15] if isinstance(facts[k], list) else facts[k]
    return said


__all__ = ["analyze", "tell", "references", "key", "mark", "letter"]
