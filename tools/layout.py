"""Finds the best layout for a page and turns it into the smallest set of changes.

A model says once what the columns mean and what the reader needs (the specification). Everything else is local:
- `candidates` lists possible layouts, in the parts Great Tables uses: heading, column labels, row groups with labels, body.
- `limits` are never broken: integrity, what the request allows, what the person approved or set by hand.
- `cost` weighs what is merely better or worse, as Draco does with soft constraints. The cheapest layout wins.
- `Design` applies it through the edit engine, so the result is predicted, compared with the live page and can be undone.
"""
import itertools
import re

import edits
from analyze import key
from design import CARD, INK, LINE, MUTED, NUMERIC, THEMES, TONES, FONT, color, letter, text_px
from edits import EditError, fold

LEVELS = {      # what each kind of request may touch
    "targeted": {"looks"},
    "visual": {"looks", "widths", "freeze"},
    "structure": {"looks", "widths", "freeze", "rows", "columns", "hide"},
    "redesign": {"looks", "widths", "freeze", "rows", "columns", "hide", "heading", "summary", "choices"}}
WEIGHTS = {"repeats": 2.0, "too_wide": 1.5, "priority": 1.2, "groups": 1.5, "meaning": 2.0, "disruption": .5, "hidden": .5, "length": .4, "cramped": 1.0, "echo": .6}
ROLES = ["label", "code", "category", "status", "time", "measure", "flag", "contact", "note", "empty"]
SCREEN = 1150       # pixels that fit beside each other on a small laptop
MAX_ROWS = 2000


def contrast(a, b):
    def light(h):
        parts = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b_ = [p / 12.92 if p <= .04045 else ((p + .055) / 1.055) ** 2.4 for p in parts]
        return .2126 * r + .7152 * g + .0722 * b_
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + .05) / (y + .05)


# --- The specification ----------------------------------------------------

def settle(spec, facts):
    """Fit the model's specification to the real page. What does not exist is dropped, never guessed."""
    names = {fold(c["name"]): c["name"] for c in facts["columns"]}
    known = {c["name"]: c for c in facts["columns"]}
    columns = {n: {"role": c["role"], "importance": 2, "tones": {}} for n, c in known.items()}
    for c in spec.get("columns", []):
        n = names.get(fold(c.get("name", "")))
        if not n:
            continue
        role = c.get("role") if c.get("role") in ROLES else known[n]["role"]
        if known[n]["role"] in ("time", "flag", "empty") or role in ("time", "flag") and known[n]["type"] == "text" and role == "flag":
            role = known[n]["role"]     # types are facts
        columns[n] = {"role": role, "importance": min(3, max(1, int(c.get("importance") or 2))),
                      "tones": {t["value"]: t["tone"] for t in c.get("tones", []) if t.get("tone") in TONES}}
    pick = lambda items: [names[fold(x)] for x in items if fold(x) in names]     # noqa: E731
    reading = list(dict.fromkeys(pick(spec.get("column_order") or [])))
    return {**spec, "columns": columns, "group_by": pick(spec.get("group_by", [])), "asked_for": spec.get("asked_for") or [],
            "column_order": reading + [n for n in known if n not in reading] if reading else [],
            "order_by": [{"column": names[fold(o["column"])], "descending": bool(o.get("descending"))}
                         for o in spec.get("order_by", []) if fold(o.get("column", "")) in names],
            "theme": spec.get("theme") if spec.get("theme") in THEMES else "ocean",
            "summary": [s for s in spec.get("summary", []) if fold(s.get("column", "")) in names][:5]}


# --- Candidates -----------------------------------------------------------

def widths(facts, spec):
    out, more = {}, 14 / 11 if spec.get("letters") == "large" else 1
    for c in facts["columns"]:
        role = spec["columns"][c["name"]]["role"]
        cap = 340 if role == "note" else 280 if role in ("label", "contact") else 220
        need = c["longest_px"] if c["longest_px"] + 24 <= cap or role in ("contact", "code", "time") else c["typical_px"]
        room = min(cap if role not in ("contact", "code") else 360, max(need * 1.08 + 28, c["word_px"] + 30, 60))
        out[c["name"]] = round(room * more)
    return out


def group_sizes(facts, page, name):
    c, sizes = page.column(name), {}
    for r in page.of("data"):
        v = fold(page.cell(r, c)["t"])
        if v:
            sizes[v] = sizes.get(v, 0) + 1
    return sizes


def in_runs(page, name, rows):
    """Whether entries with the same value already stand together, with entries that have none (a break, a holiday) in between."""
    c, met, before = page.column(name), set(), None
    for v in (fold(page.cell(r, c)["t"]) for r in rows):
        if v and v != before and v in met:
            return False
        met.add(v)
        before = v or None
    return True


def places(facts, page, cand):
    """All columns in their new order. What is out of sight goes to the end, so that titles and headings stand where they are seen."""
    now, gone = [c["name"] for c in facts["columns"]], {*cand["hide"], *cand["already_hidden"]}
    shown = [c["name"] for c in facts["columns"] if not c["hidden"]]
    if cand["order"] == shown and not (now[0] in gone and (page.head or cand["group"] or facts["groups"] or page.of("total"))):
        return now
    return [n for n in cand["order"] if n not in gone] + [n for n in now if n in gone]


def candidates(facts, spec, page, level, ir):
    """Every layout worth weighing. Each is a plain dict, so it can be stored and explained."""
    allow, known = LEVELS[level], {c["name"]: c for c in facts["columns"]}
    shown = [c["name"] for c in facts["columns"] if not c["hidden"]]
    hidden_now = [c["name"] for c in facts["columns"] if c["hidden"]]
    groups = [None]
    if "rows" in allow and not facts["groups"]:
        for n in spec["group_by"] + [c["name"] for c in facts["columns"] if spec["columns"][c["name"]]["role"] in ("category", "status", "time")]:
            if n not in groups and known[n]["distinct"] >= 2 and known[n]["filled"] >= facts["entries"] * (.5 if n in spec["group_by"] else 1):
                groups.append(n)
    rank = {"label": 0, "code": .3, "time": .2, "status": .5, "category": .6, "measure": .7, "flag": .8, "contact": 1.5, "note": 1.8, "empty": 3}
    by_importance = sorted(shown, key=lambda n: (-spec["columns"][n]["importance"], rank[spec["columns"][n]["role"]], known[n]["index"]))
    pinned = [shown[0]] + [n for n in by_importance if n != shown[0]]       # titles and headings live in the first column
    reading = [n for n in spec["column_order"] if n in shown]
    orders = [shown]
    for o in (reading, by_importance, pinned):
        if o and o not in orders and "columns" in allow:
            orders.append(o)
    ways = [False, True] if "hide" in allow and any(c["constant"] or c["filled"] == 0 for c in facts["columns"]) else [False]
    sorts = [[]] + ([spec["order_by"]] if spec["order_by"] and "rows" in allow and not facts["groups"] else [])
    out = []
    for g, order, tidy, sort in itertools.product(groups[:6], orders + [None], ways, sorts):
        if order is None:       # the smallest move that lets the column of the headings step aside
            if not g or g != shown[0] or "columns" not in allow:
                continue
            order = shown[1:] + [g]
        lifted = [b for b in facts["settles"].get(g, []) if not known[b]["constant"] and known[b]["filled"] >= known[g]["filled"] * .5
                  and spec["columns"][b]["role"] in ("label", "category", "time") and not known[b]["formula"]
                  and known[b]["longest_px"] < 330 and known[b]["distinct"] > 1][:2] if g else []
        for lift in ([False, True] if lifted and "hide" in allow else [False]):
            for key_shown in ([True, False] if g and "hide" in allow else [True]):
                hide = [c["name"] for c in facts["columns"] if tidy and (c["constant"] or c["filled"] == 0) and c["name"] in shown and c["name"] != g]
                hide += lifted if lift else []
                hide += [g] if g and not key_shown else []
                out.append({"group": g, "lift": lifted if lift else [], "hide": hide, "order": list(order), "sort": sort,
                            "already_hidden": hidden_now})
    return out


def known_gaps(page, name):
    c = page.column(name)
    return any(not page.cell(r, c)["t"].strip() for r in page.of("data"))


def permutation(facts, spec, page, cand):
    """The new order of the entries, as row numbers now. Entries that count as equal keep their order."""
    body = page.of("data")
    if not cand["group"] and not cand["sort"]:
        return body
    parts = [(cand["sort"][i]["column"], cand["sort"][i]["descending"]) for i in range(len(cand["sort"]))]
    out = list(body)
    for name, down in reversed(parts):
        c = page.column(name)
        full = [r for r in out if page.cell(r, c)["t"].strip()]
        out = sorted(full, key=lambda r: key(page.cell(r, c)), reverse=down) + [r for r in out if r not in set(full)]
    if cand["group"] and known_gaps(page, cand["group"]) and in_runs(page, cand["group"], out):
        return out              # the sequence says something: breaks stay between the parts they separate
    if cand["group"]:
        c, tones = page.column(cand["group"]), [fold(v) for v in spec["columns"][cand["group"]]["tones"]]
        first = {}
        for r in body:
            first.setdefault(fold(page.cell(r, c)["t"]), len(first))

        def place(r):
            x = page.cell(r, c)
            v = fold(x["t"])
            if not v:
                return (3, 0, 0)
            if v in tones:                      # statuses in the order the model gave them
                return (0, tones.index(v), 0)
            k = key(x)
            return (1, *k[:2]) if k[0] == 0 else (2, first[v], 0)
        out = sorted(out, key=place)
    return out


# --- Limits: never broken --------------------------------------------------

def totals_follow(page, first):
    """Whether the word "Total" can step over to the column that becomes the first one."""
    c = page.column(first)
    return all(c == 0 or page.filled(r)[0] == 0 and c not in page.filled(r) and page.cell(r, 0)["v"] and "stringValue" in page.cell(r, 0)["v"]
               for r in page.of("total"))


def limits(facts, spec, page, cand, level, ir):
    """Reasons why this layout is not allowed. Empty means it is."""
    no, allow, cannot = [], LEVELS[level], facts["cannot"]
    known = {c["name"]: c for c in facts["columns"]}
    approved = {a["what"]: a["value"] for a in ir.get("approved", [])}
    kept = {p["what"]: p.get("value") for p in ir.get("protected", [])}
    moved = permutation(facts, spec, page, cand) != page.of("data")
    now = [c["name"] for c in facts["columns"] if not c["hidden"]]
    if (cand["group"] or moved) and ("rows" not in allow or "rows" in cannot):
        no.append(cannot.get("rows", "the request does not call for moving rows"))
    if moved and "order" in cannot:
        no.append(cannot["order"])
    if cand["group"]:
        sizes = group_sizes(facts, page, cand["group"])
        if "headings" in cannot:
            no.append(cannot["headings"])
        if len(sizes) < 2 or facts["entries"] < 1.6 * len(sizes) or len(sizes) > 40:
            no.append("the groups would be too small or too many")
        if page.ncols < 3:
            no.append("too few columns for headings")
    every, target = [c["name"] for c in facts["columns"]], places(facts, page, cand)
    if target != every:
        if "columns" not in allow or "columns" in cannot:
            no.append(cannot.get("columns", "the request does not call for moving columns"))
        if page.merges:
            no.append("some cells are merged")
        if ((facts["header_row"] > 1 or facts["groups"]) and not facts["loose_titles"] or not totals_follow(page, target[0])) and target[0] != every[0]:
            no.append("titles, headings and totals stand in the first column")
    if cand["hide"] and "hide" not in allow:
        no.append("the request does not call for hiding columns")
    if len([n for n in now if n not in cand["hide"]]) < 2:
        no.append("too little would stay visible")
    if any(known[n]["listed"] or known[n]["formula"] or spec["columns"][n]["role"] in ("status", "flag") for n in cand["hide"] if n != cand["group"] and not known[n]["constant"]
           and known[n]["filled"]):
        no.append("people work in a column that would be hidden")
    if "columns" in kept and cand["order"] != now:
        no.append("you arranged the columns yourself")
    if "groups" in kept and cand["group"]:
        no.append("you removed the headings yourself")
    for n in kept.get("visible") or []:
        if n in cand["hide"]:
            no.append(f"you made {n} visible yourself")
    if "group" in approved and not facts["groups"] and cand["group"] != approved["group"]:
        no.append("you approved another grouping")
    if approved.get("order") and [n for n in cand["order"] if n in approved["order"]] != [n for n in approved["order"] if n in cand["order"]]:
        no.append("you approved another order of columns")
    return no


# --- Preferences: better or worse ------------------------------------------

def cost(facts, spec, page, cand, level):
    known = {c["name"]: c for c in facts["columns"]}
    visible = [n for n in cand["order"] if n not in cand["hide"]]
    rows, body = permutation(facts, spec, page, cand), page.of("data")
    group = page.column(cand["group"]) if cand["group"] else None
    repeats = seen = 0
    for n in visible:
        c, before = known[n]["index"], None
        for r in rows:
            v = fold(page.cell(r, c)["t"])
            seen += 1
            if v and v == before and known[n]["type"] == "text":
                repeats += 1 if n == cand["group"] or known[n]["constant"] else .5
            before = v
    wide = widths(facts, spec)
    total = sum(wide[n] for n in visible)
    weight = [spec["columns"][n]["importance"] for n in visible]
    if spec["column_order"]:        # the order in which the reader looks for things
        weight = [-spec["column_order"].index(n) for n in visible]
    pairs = [(a, b) for i, a in enumerate(weight) for b in weight[i + 1:]]
    out = {"repeats": repeats / max(1, seen), "too_wide": min(1, max(0, total - SCREEN) / 700),
           "priority": sum(b > a for a, b in pairs) / max(1, len(pairs)),
           "cramped": sum(known[n]["longest_px"] > 3 * wide[n] for n in visible) / max(1, len(visible))}
    if group is not None:
        sizes = list(group_sizes(facts, page, cand["group"]).values())
        out["groups"] = .5 * sum(s == 1 for s in sizes) / len(sizes) + .5 * min(1, max(0, len(sizes) - 7) / 12)
        out["length"] = len(sizes) / max(1, len(rows))
    wished = spec["group_by"]
    # What the reader looks for first counts most. A neater layout that answers another question is no improvement.
    out["meaning"] = (min(1, wished.index(cand["group"]) * .8) if cand["group"] in wished else 1 if cand["group"] else .9 if wished else 0)
    if spec["order_by"] and not cand["sort"]:
        out["meaning"] += .3
    now = [c["name"] for c in facts["columns"] if not c["hidden"]]
    out["disruption"] = (sum(a != b for a, b in zip(rows, body)) / max(1, len(body)) + sum((cand["order"].index(a) > cand["order"].index(b)) for i, a in enumerate(now) for b in now[i + 1:]) / max(1, len(now) * (len(now) - 1) / 2)) / 2 * (1.6 if level == "structure" else .6)
    out["echo"] = float(bool(cand["group"]) and cand["group"] in visible)       # the heading says it already
    out["hidden"] = min(1, sum(not known[n]["constant"] and known[n]["filled"] > 0 and n != cand["group"] and n not in cand["lift"] for n in cand["hide"]) * .1)      # still said in the heading
    return sum(WEIGHTS[k] * v for k, v in out.items()), {k: round(WEIGHTS[k] * v, 3) for k, v in out.items() if v}


def unmet(facts, spec, page, cand, saved_group=None):
    """What the person asked for in so many words and this layout does not do."""
    out, want = [], spec["asked_for"]
    if "group_by" in want and spec["group_by"] and (cand["group"] or saved_group) != spec["group_by"][0]:
        out.append(f"headings by {spec['group_by'][0]}")
    shown = [n for n in places(facts, page, cand) if n not in cand["hide"] and n not in cand["already_hidden"]]
    if "column_order" in want and spec["column_order"] and shown != [n for n in spec["column_order"] if n in shown]:
        out.append("the order of the columns")
    if "order_by" in want and spec["order_by"] and cand["sort"] != spec["order_by"]:
        if permutation(facts, spec, page, {**cand, "group": None, "sort": spec["order_by"]}) != page.of("data"):
            out.append("the order of the entries")
    if "title" in want and facts["header_row"] > 1:
        out.append("a new title")
    return out


def rank(facts, spec, page, level, ir):
    """Allowed layouts, best first: [(cost, reasons, candidate)], and why others were refused."""
    good, refused = [], {}
    for cand in candidates(facts, spec, page, level, ir):
        no = limits(facts, spec, page, cand, level, ir)
        if no:
            for reason in no:
                refused[reason] = refused.get(reason, 0) + 1
            continue
        good.append((*cost(facts, spec, page, cand, level), cand))
    good.sort(key=lambda x: x[0])
    return good, refused


def sketch(facts, spec, page, cand):
    """A layout in words, for a person or a model to choose from."""
    parts = [f"rows under headings by {cand['group']}" if cand["group"] else "one plain list"]
    if cand["lift"]:
        parts.append(f"{' and '.join(cand['lift'])} said once in each heading")
    parts.append("columns: " + ", ".join(n for n in cand["order"] if n not in cand["hide"]))
    if cand["sort"]:
        parts.append("sorted by " + ", ".join(o["column"] for o in cand["sort"]))
    return "; ".join(parts)


# --- Applying it -----------------------------------------------------------

class Design(edits.Edit):
    """Adds the larger design steps to the edit engine. Every change also records how to undo it."""

    def __init__(self, page, raw):
        super().__init__(page)
        self.raw, self.undo, self.want_sizes, self.rules_added, self.exact = raw, [], {}, 0, False
        self.results, self.room, self.cents_in = [], {}, {}        # totals to be proved, and the width they need
        meta = (raw.get("data") or [{}])[0].get("columnMetadata") or []
        self.sizes = [(m.get("pixelSize", 100), bool(m.get("hiddenByUser"))) for m in meta] + [(100, False)] * 60

    def back(self, *requests):
        self.undo[0:0] = requests

    def insert(self, at, n):
        super().insert(at, n)
        self.back({"deleteDimension": {"range": self.span("ROWS", at, at + n)}})

    def type(self, r, c, text):
        self.put(r, c, re.sub(r"[\"\n\t]", " ", str(text)).strip().lstrip("=+"))

    def reorder(self, rows):
        """Put the entries in this order in one go. References to the whole list keep working."""
        p, body = self.page, self.page.of("data")
        if rows == body:
            return
        if sorted(rows) != body or len(body) > MAX_ROWS or body != list(range(body[0], body[-1] + 1)):
            raise EditError("these rows cannot be put in another order")
        a, b, c = body[0], body[-1] + 1, p.gridcols
        spot = {r: i for i, r in enumerate(rows)}

        def by(ranks):
            return [{"appendDimension": {"sheetId": p.id, "dimension": "COLUMNS", "length": 1}},
                    {"updateCells": {"range": {**self.box(a, b, c, c + 1)}, "fields": "userEnteredValue",
                                     "rows": [{"values": [{"userEnteredValue": {"numberValue": n}}]} for n in ranks]}},
                    {"sortRange": {"range": self.box(a, b, 0, c + 1), "sortSpecs": [{"dimensionIndex": c, "sortOrder": "ASCENDING"}]}},
                    {"deleteDimension": {"range": self.span("COLUMNS", c, c + 1)}}]
        self.requests += by([spot[r] for r in body])
        self.back(*by([r - a for r in rows]))
        for r in body:
            p.cell(r, p.ncols - 1)
        p.rows[a:b] = [p.rows[r] for r in rows]
        for row in p.rows[a:b]:
            for x in row:
                x["free"] = True        # looks travel with the entry; contents are still compared
        moved = sum(x != y for x, y in zip(rows, body))
        self.facts.append(f"put {edits.count(moved, 'row')} in a better order")

    def close_gaps(self):
        """Empty rows between entries go when headings take over their work."""
        p = self.page
        gaps = [r for r in range(p.head + 1, p.last() + 1) if p.kind(r) == "blank"]
        for r in reversed(gaps):
            self.add("deleteDimension", range=self.span("ROWS", r, r + 1))
            self.back({"insertDimension": {"range": self.span("ROWS", r, r + 1), "inheritFromBefore": False}})
            del p.rows[r]
            p.nrows -= 1

    def carry(self, r, a, b):
        """Move one cell within its row, as cut and paste does: formulas that use it keep working."""
        for x, y, keep in ((a, b, self.add), (b, a, lambda k, **v: self.back({k: v}))):
            keep("cutPaste", source=self.box(r, r + 1, x, x + 1), destination={"sheetId": self.page.id, "rowIndex": r, "columnIndex": y}, pasteType="PASTE_NORMAL")

    def move_columns(self, order, shown):
        """`order` holds every column, `shown` the ones that stay visible."""
        p, before = self.page, self.page.names()
        if order == before:
            return
        if set(order) != set(before) or p.merges:
            raise EditError("these columns cannot be moved")
        alone = [r for r in [*range(p.head), *p.of("group")] if p.filled(r) == [0]] + p.of("total")
        block = [r for r in range(p.head) if len(p.filled(r)) > 1]       # totals above the list keep their places as well
        for r in block:
            p.cell(r, 2 * p.ncols - 1)
            for c in p.filled(r):
                self.carry(r, c, p.ncols + c)
                p.rows[r][c], p.rows[r][p.ncols + c] = {**p.rows[r][p.ncols + c], "free": True}, {**p.rows[r][c], "free": True}
        for to, name in enumerate(order):
            at = p.names().index(name)
            if at == to:
                continue
            self.add("moveDimension", source=self.span("COLUMNS", at, at + 1), destinationIndex=to)
            self.back({"moveDimension": {"source": self.span("COLUMNS", to, to + 1), "destinationIndex": at + 1}})
            for row in p.rows:
                while len(row) < p.ncols:
                    row.append({"v": None, "e": {}, "t": "", "f": {}, "d": None, "k": "text", "bold": False})
                row.insert(to, row.pop(at))
            self.sizes.insert(to, self.sizes.pop(at))
        now = p.names().index(before[0])
        for r in alone if now else []:      # titles and headings stay at the left edge
            self.carry(r, now, 0)
            row = p.rows[r]
            row[0], row[now] = row[now], {**row[0], "free": True}
            row[0]["free"] = True
        for r in block:
            for c in [c for c in p.filled(r) if c >= p.ncols]:
                self.carry(r, c, c - p.ncols)
                p.rows[r][c - p.ncols], p.rows[r][c] = p.rows[r][c], {**p.rows[r][c - p.ncols], "free": True}
        if [n for n in order if n in shown] != [n for n in before if n in shown]:
            self.facts.append(f"put the columns in this order: {', '.join(n for n in order if n in shown)}")

    def strip(self, labels, hidden):
        """Take away headings that this program made earlier, and show what it hid."""
        p = self.page
        rows = p.of("group")
        if any(p.cell(r, 0)["t"] not in labels for r in rows):
            raise EditError("some headings were written by the person")
        for r in reversed(rows):
            text, look = p.cell(r, 0)["t"], p.cell(r, 0)["f"]
            self.add("deleteDimension", range=self.span("ROWS", r, r + 1))
            del p.rows[r]
            p.nrows -= 1
            self.back({"insertDimension": {"range": self.span("ROWS", r, r + 1), "inheritFromBefore": False}},
                      {"updateCells": {"range": self.box(r, r + 1, 0, 1), "fields": "userEnteredValue,userEnteredFormat",
                                       "rows": [{"values": [{"userEnteredValue": {"stringValue": text}, "userEnteredFormat": look}]}]}})
        for c, n in enumerate(p.names()):
            if n in hidden and self.sizes[c][1]:
                self.add("updateDimensionProperties", range=self.span("COLUMNS", c, c + 1), properties={"hiddenByUser": False}, fields="hiddenByUser")
                self.back({"updateDimensionProperties": {"range": self.span("COLUMNS", c, c + 1), "properties": {"hiddenByUser": True}, "fields": "hiddenByUser"}})

    def headings(self, name, lift):
        p, c = self.page, self.page.column(name)
        body, starts = p.of("data"), []
        for r in body:
            if not starts or fold(p.cell(r, c)["t"]) != fold(p.cell(starts[-1], c)["t"]):
                starts.append(r)
        # A few entries without a value stand on their own between the groups; many of them need a heading as well.
        ends = starts[1:] + [body[-1] + 1]
        starts = [r for r, end in zip(starts, ends) if p.cell(r, c)["t"].strip() or end - r > 3]
        labels = []
        for r in starts:
            text = p.cell(r, c)["t"].strip()
            if not text:
                labels.append(f"{name}: –")
                continue
            plain = not re.search(r"[A-Za-z\u00C0-\uFFFF]{2}", text)      # "2" says little, "Table 2" does
            extra = [(n, p.cell(r, p.column(n))["t"].strip()) for n in lift]
            labels.append("   ·   ".join([f"{name} {text}" if plain else text, *[f"{n}: {e}" for n, e in extra if e]]))
        for r, label in reversed(list(zip(starts, labels))):
            self.insert(r, 1)
            self.type(r, 0, label)
            p.cell(r, 0)["bold"] = True
        self.facts.append(f"grouped the entries under {len(starts)} headings by {name}")

    def say_once(self, facts, page, hide):
        """A value that is the same everywhere may leave the list only if the page still says it."""
        above = " ".join(facts["above"])
        lost = [(c["name"], page.cell(page.of("data")[0], c["index"])["t"]) for c in facts["columns"] if c["constant"] and (c["hidden"] or c["name"] in hide)]
        return [f"{n}: {t}" for n, t in lost if t not in above]

    def heading_block(self, title, subtitle, summary):
        """A title, and optionally a line of totals, above a list that has none."""
        p = self.page
        full = any(all(p.cell(r, c)["t"] for r in p.of("data")) for c in range(1, p.ncols))
        summary = [s for s in summary if s["how"] != "count" or p.column(s["column"]) or full]      # headings would be counted too
        lines = 1 + bool(subtitle) + (3 if summary else 1)
        self.insert(0, lines)
        p.head += lines
        self.type(0, 0, title)
        if subtitle:
            self.type(1, 0, subtitle)
        first, end = p.head + 2, f"{p.of('data')[-1] + 1}" if p.of("total") else ""     # never count the page's own total again
        at = 1 + bool(subtitle)
        spots = [c for c in range(p.ncols) if not self.want_sizes.get(p.names()[c], {}).get("hidden") and not self.sizes[c][1]]
        for spot, s in zip(spots, summary):
            col = p.column(s["column"])
            if s["how"] == "count" and col == 0:    # the first column also holds headings
                col = next((c for c in range(1, p.ncols) if all(p.cell(r, c)["t"] for r in p.of("data"))), 0)
            col = letter(col)
            area, wanted = f"{col}{first}:{col}{end}", str(s.get("value", "")).replace('"', '""')
            formula = {"count": f"=COUNTA({area})", "count_if": f'=COUNTIF({area},"{wanted}")', "sum": f"=SUM({area})", "average": f"=IFERROR(AVERAGE({area}),0)",
                       "min": f"=MIN({area})", "max": f"=MAX({area})"}[s["how"]]
            self.type(at, spot, s["label"])
            self.add("updateCells", range=self.box(at + 1, at + 2, spot, spot + 1), fields="userEnteredValue",
                     rows=[{"values": [{"userEnteredValue": {"formulaValue": formula}}]}])
            name, entries = s["column"], [p.cell(r, p.column(s["column"])) for r in p.of("data")]
            numbers = [x["e"]["numberValue"] for x in entries if "numberValue" in x["e"]]
            right = {"count": sum(bool(x["t"].strip()) for x in entries), "count_if": sum(fold(x["t"]) == fold(str(s.get("value", ""))) for x in entries),
                     "sum": sum(numbers), "average": sum(numbers) / max(1, len(numbers)), "min": min(numbers, default=0), "max": max(numbers, default=0)}[s["how"]]
            self.results.append((at + 1, spot, right, s["label"]))
            shown = max((x["t"] for x in entries), key=len, default="") if s["how"] in ("min", "max") else f"{right:,.2f}" if self.cents_in.get(name) else f"{right:,.0f}"
            self.room[p.names()[spot]] = round(max(text_px(shown, 16) * .95, text_px(s["label"], 10)) + 20)
            p.cell(at + 1, spot).update(v={"formulaValue": formula}, t="(worked out)", e={}, bold=True)
            if s["how"] in ("sum", "average"):
                p.cell(at + 1, spot)["amount"] = "#,##0.00" if self.cents_in.get(name) else "#,##0"
        self.summary_at = at if summary else None
        self.spots = spots[:len(summary)]
        self.facts.append("added a title" + (f" and {edits.count(len(summary), 'total')} that update by themselves" if summary else ""))

    def paint(self, rows, columns, wanted):
        """Only what does not look like that yet."""
        wanted = {k: v for k, v in wanted.items() if v is not None}

        def differs(r, c):
            x = self.page.cell(r, c)
            for path, v in wanted.items():
                got = x["f"]
                for k in path:
                    got = (got or {}).get(k)
                if x.get("free") or not edits.same(v, x.get("want", {}).get(path, got)):
                    return True
            return False
        by = {}
        for c in columns:
            by.setdefault(tuple(r for r in rows if differs(r, c)), []).append(c)
        for some, cols in by.items():
            if some:
                super().paint(list(some), cols, wanted)

    def looks(self, facts, spec, density, group=None):
        """Column labels, body, group labels and heading: one quiet system of size, weight and color."""
        p, (accent, tint) = self.page, THEMES[spec["theme"]]
        every, before = list(range(p.ncols)), len(self.requests)
        text = 14 if spec.get("letters") == "large" else 11
        font, ink, fill = ("textFormat", "fontFamily"), ("textFormat", "foregroundColorStyle"), ("backgroundColorStyle",)
        size, bold, middle = ("textFormat", "fontSize"), ("textFormat", "bold"), ("verticalAlignment",)
        side, wrap = ("horizontalAlignment",), ("wrapStrategy",)
        self.paint([p.head], every, {font: FONT, size: text, bold: True, fill: color(accent), ink: color("#FFFFFF"), middle: "MIDDLE", wrap: "WRAP"})
        body, wide = p.of("data"), widths(facts, spec)
        self.paint(body, every, {font: FONT, size: text, middle: "MIDDLE"})
        self.paint([p.head, *body, *p.of("group"), *p.of("total")], every, {("padding", side_): px for side_, px in (("left", 8), ("right", 8), ("top", 4), ("bottom", 4))})
        self.paint(p.of("total"), every, {font: FONT, size: text, bold: True, fill: color(CARD), middle: "MIDDLE"})
        for c, n in enumerate(p.names()):
            info = next(x for x in facts["columns"] if x["name"] == n)
            role = spec["columns"][n]["role"]
            right = info["type"] in ("number", "percent") and role != "code"
            place = "RIGHT" if right else "CENTER" if role in ("status", "flag") else "LEFT"
            self.paint([p.head, *body], [c], {side: place})
            if info["type"] == "text":
                self.paint(body, [c], {wrap: "WRAP"})
            if role in ("note", "contact"):
                self.paint(body, [c], {ink: color(MUTED)})
            if info["plain_number"] and role == "measure" and info["largest"] >= 1000 and not re.search(r"year|jahr|ann[eé]e|año", n, re.I):
                self.paint([*body, *p.of("total")], [c], {("numberFormat", "type"): "NUMBER", ("numberFormat", "pattern"): "#,##0.00" if info["decimals"] else "#,##0"})
        self.paint(p.of("group"), every, {font: FONT, size: text + 1, bold: True, fill: color(tint), ink: color(accent), middle: "MIDDLE", wrap: "OVERFLOW_CELL", side: "LEFT"})
        if group:       # what stands between the groups: quiet bands of their own
            c, lead = p.column(group), next((n for n in p.names() if spec["columns"][n]["role"] == "label"), None)
            alone = [r for r in body if not p.cell(r, c)["t"].strip()]
            if len(alone) <= len(body) * .5:
                self.paint(alone, every, {fill: color(CARD)})
                self.paint([r for r in alone if len(p.filled(r)) > 1], [p.column(lead)] if lead else [], {bold: True})
        self.paint(p.of("title"), every, {("padding", "left"): 8, ("padding", "right"): 8})
        for r in p.of("title"):
            if r == p.filled(r)[0] == 0 or r == p.of("title")[0]:
                self.paint([r], [0], {font: FONT, size: 18, bold: True, ink: color(INK), wrap: "OVERFLOW_CELL"})
            elif getattr(self, "summary_at", None) in (r, r - 1):
                value = r != self.summary_at
                self.paint([r], self.spots, {font: FONT, size: 16 if value else 10, bold: value, ink: color(INK if value else MUTED), fill: color(CARD), side: "LEFT", wrap: "OVERFLOW_CELL" if value else "WRAP"})
                for c in self.spots if value else []:
                    if p.cell(r, c).get("amount"):
                        self.paint([r], [c], {("numberFormat", "type"): "NUMBER", ("numberFormat", "pattern"): p.cell(r, c)["amount"]})
            elif p.filled(r) == [0]:
                self.paint([r], [0], {font: FONT, size: text, ink: color(MUTED), wrap: "OVERFLOW_CELL"})
        if len(self.requests) > before:
            line = {"style": "SOLID", "colorStyle": color(LINE)}
            for a, b in edits.runs(body):
                self.add("updateBorders", range=self.box(a, b, 0, p.ncols), bottom=line, innerHorizontal=line)
            self.ignore.add("borders")
            for rows, px in ((p.of("group"), 34), ([p.head], 36), (p.of("title")[:1], 40)):
                for a, b in edits.runs(rows):
                    self.add("updateDimensionProperties", range=self.span("ROWS", a, b), properties={"pixelSize": px}, fields="pixelSize")
            if any(text_px(n) * 1.1 + 20 > wide[n] for n in p.names() if n in wide):     # a long name needs more than one line
                self.add("autoResizeDimensions", dimensions=self.span("ROWS", p.head, p.head + 1))
            for a, b in edits.runs(body):
                self.add("autoResizeDimensions", dimensions=self.span("ROWS", a, b))
            self.facts.append("gave headings, labels and entries one clear, readable style")
        return wide

    def set_sizes(self, wide, hide, kept):
        changed, hid = 0, []
        for c, n in enumerate(self.page.names()):
            px, hidden = self.sizes[c]
            hides = n in hide and not hidden
            target = wide[n] if n in wide and n not in kept and abs(wide[n] - px) > 8 else px
            if target != px:
                changed += 1
                self.add("updateDimensionProperties", range=self.span("COLUMNS", c, c + 1), properties={"pixelSize": target}, fields="pixelSize")
            if hides:
                hid.append(n)
                self.add("updateDimensionProperties", range=self.span("COLUMNS", c, c + 1), properties={"hiddenByUser": True}, fields="hiddenByUser")
            if target != px or hides:
                self.back({"updateDimensionProperties": {"range": self.span("COLUMNS", c, c + 1), "properties": {"pixelSize": px, "hiddenByUser": hidden},
                                                         "fields": "pixelSize,hiddenByUser"}})
            self.want_sizes[n] = {"px": target, "hidden": hidden or hides}
        if changed:
            self.facts.append(f"fitted the width of {edits.count(changed, 'column')} to what is in them")
        if hid:
            self.facts.append(f"put {', '.join(hid)} out of sight, because it is said elsewhere or is always the same; nothing was deleted")

    def freeze(self):
        p, now = self.page, self.raw.get("properties", {}).get("gridProperties", {}).get("frozenRowCount", 0)
        if p.head > 7 or now == p.head + 1:
            return
        self.op_freeze_header()
        self.back({"updateSheetProperties": {"properties": {"sheetId": p.id, "gridProperties": {"frozenRowCount": now}}, "fields": "gridProperties.frozenRowCount"}})

    def condition(self, c, rows, formula, look):
        self.add("addConditionalFormatRule", index=0, rule={"ranges": [self.box(rows[0], rows[-1] + 1, c, c + 1)], "booleanRule": {
            "condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": formula}]}, "format": look}})
        self.back({"deleteConditionalFormatRule": {"sheetId": self.page.id, "index": 0}})
        self.rules_added += 1

    def tones(self, facts, spec, choices):
        """Color each status by its meaning. Rules of the person's own are left alone."""
        p, body, named = self.page, self.page.of("data"), []
        for n, s in spec["columns"].items():
            info = next(x for x in facts["columns"] if x["name"] == n)
            if s["role"] != "status" or any(a <= info["index"] < b for a, b in facts["colored"]):
                continue
            c = p.column(n)
            there = {fold(p.cell(r, c)["t"]): p.cell(r, c)["t"].strip() for r in body if p.cell(r, c)["t"].strip()}
            tones = {v: t for v, t in s["tones"].items() if fold(v) in there}
            for v, tone in tones.items():
                back, ink = TONES[tone]
                self.condition(c, body, f'=${letter(c)}{body[0] + 1}="{there[fold(v)].replace(chr(34), chr(34) * 2)}"',
                               {"backgroundColorStyle": color(back), "textFormat": {"foregroundColorStyle": color(ink)}})
            if tones:
                named.append(n)
            if choices and not info["listed"] and not info["formula"] and 2 <= len(there) <= 8 and info["type"] == "text":
                more = [v for v in s["tones"] if fold(v) not in there]
                self.rule(c, body, {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in [*there.values(), *more]]},
                                    "strict": False, "showCustomUi": True})
                self.facts.append(f"{n} now has a list to choose from; other words can still be typed")
        if named:
            self.facts.append(f"{', '.join(named)} now {'has' if len(named) == 1 else 'have'} a color for each meaning")

    def fade_repeats(self, facts, names):
        done = []
        for n in names:
            info = next(x for x in facts["columns"] if x["name"] == n)
            body = self.page.of("data")
            if any(a <= info["index"] < b for a, b in facts["colored"]) or len(body) < 3:
                continue
            c = self.page.column(n)
            at, r = letter(c), body[0] + 2
            self.condition(c, body[1:], f'=AND(${at}{r}<>"",${at}{r}=${at}{r - 1})', {"textFormat": {"foregroundColorStyle": color("#8A94A0")}})
            done.append(n)
        if done:
            self.facts.append(f"faded repeated values in {', '.join(done)}")


def repeated(page, name):
    """How often an entry says the same as the one above it."""
    c, rows = page.column(name), page.of("data")
    texts = {r: fold(page.cell(r, c)["t"]) for r in rows}
    return sum(bool(texts[r]) and texts.get(r - 1) == texts[r] for r in rows) / max(1, len(rows) - 1)


def compose(raw, facts, spec, cand, level, ir):
    """The chosen layout as one verified set of changes."""
    allow, known = LEVELS[level], {c["name"]: c for c in facts["columns"]}
    page = edits.Page(raw)
    d = Design(page, raw)
    d.cents_in = {c["name"]: c["decimals"] for c in facts["columns"]}
    d.movable() if cand["group"] or cand["sort"] else None
    lost = d.say_once(facts, page, cand["hide"]) if "columns" in allow else []
    target, shown = places(facts, page, cand), [n for n in cand["order"] if n not in cand["hide"]]
    if cand["group"] or cand["sort"]:
        d.close_gaps()
    kept = {p["what"]: p.get("value") for p in ir.get("protected", []) if p["what"] != "looks" or level == "structure"}
    kept.update({a["what"]: a["value"] for a in ir.get("approved", []) if a["what"] in ("looks", "title")})
    if "rows" in allow:
        d.reorder(permutation(facts, spec, page, cand))
    if "columns" in allow:
        d.move_columns(target, shown)
    if cand["group"]:
        d.headings(cand["group"], cand["lift"])
    for n in cand["hide"]:
        d.want_sizes[n] = {"hidden": True}
    if "heading" in allow and facts["header_row"] == 1 and spec.get("title") and "title" not in kept:
        subtitle = "   ·   ".join([x for x in [spec.get("subtitle", ""), *lost] if x])
        d.heading_block(spec["title"], subtitle, spec["summary"] if "summary" in allow and facts["entries"] >= 5 else [])
    elif lost and page.head and page.filled(0):
        d.insert(1, 1)
        page.head += 1
        d.type(1, 0, "   ·   ".join(lost))
    for r in range(page.head):      # totals above the list need their room, whatever column they stand over
        if len(page.filled(r)) > 1:
            for c in page.filled(r):
                if c < page.ncols and page.cell(r, c)["t"] != "(worked out)":
                    d.room[page.names()[c]] = max(d.room.get(page.names()[c], 0), round(text_px(page.cell(r, c)["t"], 16 if page.cell(r, c)["bold"] else 10) + 24))
    if "looks" in allow and "looks" not in kept:
        wide = d.looks(facts, spec, "comfortable", cand["group"] or (ir["layout"].get("group") if ir.get("layout", {}).get("group") in known else None))
        d.tones(facts, spec, "choices" in allow)
        grouped = cand["group"] if cand["group"] not in cand["hide"] else None
        still = [c["name"] for c in facts["columns"] if c["name"] not in cand["hide"] and c["type"] == "text" and spec["columns"][c["name"]]["role"] == "category"
                 and not c["listed"] and c["name"] not in cand["hide"] and page.column(c["name"]) is not None and repeated(page, c["name"]) >= .25]
        d.fade_repeats(facts, ([grouped] if grouped else []) + [n for n in still if n != grouped][:3])
    else:
        wide = widths(facts, spec)
        d.paint(page.of("group"), list(range(page.ncols)), {("textFormat", "bold"): True, ("backgroundColorStyle",): color(CARD), ("wrapStrategy",): "OVERFLOW_CELL"})
    wide = {n: max(px, d.room.get(n, 0)) for n, px in wide.items()}
    if "widths" in allow:
        d.set_sizes(wide, cand["hide"], kept.get("widths") or [])
    if "freeze" in allow and "freeze" not in kept:
        d.freeze()
    # The old looks and lists come back last, once every row and column is in its old place again.
    rows = (raw.get("data") or [{}])[0].get("rowData") or []
    d.undo.append({"updateCells": {"range": {"sheetId": page.id, "startRowIndex": 0, "endRowIndex": len(rows), "startColumnIndex": 0, "endColumnIndex": facts["columns"][-1]["index"] + 1},
                   "fields": "userEnteredFormat,dataValidation", "rows": [{"values": [
                       {k: x[k] for k in ("userEnteredFormat", "dataValidation") if k in x} for x in r.get("values", [])]} for r in rows]}})
    return edits.within_page(d)


def problems(d, after):
    """What is not as planned on the live page, sizes included."""
    found = edits.differences(d, edits.Page(after))
    meta = (after.get("data") or [{}])[0].get("columnMetadata") or []
    live = edits.Page(after)
    for r, c, right, label in d.results:
        got = live.cell(r, c)["e"].get("numberValue")
        if got is None or abs(got - right) > 1e-6 * max(1, abs(right)):
            found.append(f"the total {label!r} is wrong")
    for c, n in enumerate(d.page.names()):
        want = d.want_sizes.get(n)
        if want and "px" in want and c < len(meta) and (bool(meta[c].get("hiddenByUser")) != want["hidden"] or abs(meta[c].get("pixelSize", 100) - want["px"]) > 2):
            found.append(f"size of {n}")
    return found


__all__ = ["LEVELS", "NUMERIC", "settle", "rank", "compose", "problems", "sketch", "contrast"]
