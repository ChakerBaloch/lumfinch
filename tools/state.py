"""What is known about the design of one page, kept between requests and checked against the live page before use.

Holds meaning (roles, what follows from what), layout, what the person approved, and what they set by hand and is
therefore left alone. It holds no entries: columns are recognized by short fingerprints of their values.
"""
import hashlib
import json
import os
import re
import time

VERSION = 1
DECISIONS = ("group", "order", "looks", "title")


def fingerprint(page):
    """Changes when anything typed on the page changes or moves."""
    from edits import value
    return hashlib.sha256(json.dumps([[value(x) if "formulaValue" not in (x["v"] or {}) else x["v"]["formulaValue"] for x in r] for r in page.rows
                                      if any(x["v"] for x in r)], default=str).replace(", null", "").encode()).hexdigest()[:16]


class States:
    def __init__(self, folder, book):
        self.folder, self.book = folder, hashlib.sha256(book.encode()).hexdigest()[:10]

    def path(self, gid, kind="json"):
        return self.folder / f"{self.book}-{int(gid)}.{kind}"

    def load(self, gid):
        """A damaged or foreign file counts as nothing known."""
        try:
            s = json.loads(self.path(gid).read_text())
            if s.get("version") == VERSION and isinstance(s.get("seen"), dict) and isinstance(s.get("layout"), dict):
                return s
        except (OSError, ValueError, AttributeError):
            pass
        return {"version": VERSION, "columns": {}, "settles": {}, "layout": {}, "approved": [], "protected": [], "seen": {}, "history": []}

    def write(self, path, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with open(part, "w") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=1))
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, path)

    def save(self, gid, state):
        self.write(self.path(gid), state)

    def keep_undo(self, gid, requests, after):
        self.write(self.path(gid, "undo"), {"after": after, "requests": requests})

    def undo(self, gid):
        try:
            return json.loads(self.path(gid, "undo").read_text())
        except (OSError, ValueError):
            return None

    def drop_undo(self, gid):
        self.path(gid, "undo").unlink(missing_ok=True)


def decide(state, decisions, said):
    """Record what the person approved or takes back. Only their own words count as proof."""
    spoken = " ".join(re.sub(r"[^\w ]", " ", said.casefold()).split())
    done = []
    for d in decisions:
        words = " ".join(re.sub(r"[^\w ]", " ", str(d.get("words", "")).casefold()).split())
        what = d.get("what")
        if what not in DECISIONS or len(words) < 3 or words not in spoken:
            continue
        state["approved"] = [a for a in state["approved"] if a["what"] != what]
        if d.get("keep"):
            if what in state["layout"] and state["layout"][what]:
                state["approved"].append({"what": what, "value": state["layout"][what], "words": d["words"][:200], "at": round(time.time())})
                done.append(what)
        else:
            state["protected"] = [p for p in state["protected"] if p["what"] != {"group": "groups", "order": "columns"}.get(what, what)]
            done.append(f"free {what}")
    return done


def protect(state, what, value=None):
    old = next((p for p in state["protected"] if p["what"] == what), None)
    if old is None:
        state["protected"].append({"what": what, "value": value, "at": round(time.time())})
    elif isinstance(value, list):
        old["value"] = sorted(set(old.get("value") or []) | set(value))


def reconcile(state, facts):
    """Bring the saved state in line with the live page. What the person changed by hand since is theirs."""
    notes, seen = [], state["seen"]
    now = {c["name"]: c for c in facts["columns"]}
    if not seen:
        return notes
    before = seen["columns"]
    gone, new = [n for n in before if n not in now], [n for n in now if n not in before]
    for old in list(gone):
        a = set(before[old]["marks"])
        match = next((n for n in new if a and len(a & set(now[n]["marks"])) >= .8 * max(len(a), len(now[n]["marks"]))), None)
        if match:
            notes.append(f"{old} is now called {match}")
            swap = lambda x: match if x == old else [swap(i) for i in x] if isinstance(x, list) else x      # noqa: E731, B023
            state["columns"] = {swap(k): v for k, v in state["columns"].items()}
            state["layout"] = {k: v if k == "headings" else swap(v) for k, v in state["layout"].items()}
            for item in state["approved"] + state["protected"]:
                item["value"] = swap(item.get("value"))
            before[match] = before.pop(old)
            gone.remove(old)
            new.remove(match)
    if gone:
        notes.append(f"no longer there: {', '.join(gone)}")
        for item in state["approved"]:
            if isinstance(item["value"], list):
                item["value"] = [v for v in item["value"] if v not in gone]
        state["approved"] = [a for a in state["approved"] if a["value"] and a["value"] not in gone]
        state["columns"] = {k: v for k, v in state["columns"].items() if k not in gone}
    if new:
        notes.append(f"new: {', '.join(new)}")
    both = [n for n in now if n in before]
    if [n for n in seen["order"] if n in both] != both:
        protect(state, "columns")
        notes.append("the columns were put in another order by hand")
    wider = [n for n in both if abs(now[n]["width"] - before[n]["width"]) > 8]
    if wider:
        protect(state, "widths", wider)
        notes.append(f"width set by hand: {', '.join(wider)}")
    back = [n for n in both if before[n]["hidden"] and not now[n]["hidden"]]
    if back:
        protect(state, "visible", back)
        notes.append(f"made visible by hand: {', '.join(back)}")
    if state["layout"].get("group") and not facts["groups"]:
        protect(state, "groups")
        state["layout"]["group"] = None
        notes.append("the group headings were removed by hand")
    if seen.get("frozen") and not facts["frozen"]:
        protect(state, "freeze")
        notes.append("the headings were set to scroll by hand")
    if seen.get("look") != facts.get("look"):
        protect(state, "looks")
        notes.append("the colors were changed by hand")
    if facts["entries"] != seen["entries"]:
        notes.append(f"{seen['entries']} entries before, {facts['entries']} now")
    return notes


def look_of(page):
    """The look of the column labels; if it differs next time, someone restyled the page."""
    x = page.cell(page.head, 0)["f"]
    rgb = (x.get("backgroundColorStyle") or {}).get("rgbColor") or {}
    text = x.get("textFormat") or {}
    return [round(rgb.get(k, 0), 2) for k in ("red", "green", "blue")] + [bool(text.get("bold")), text.get("fontSize")]


def seen(facts):
    return {"entries": facts["entries"], "order": [c["name"] for c in facts["columns"]], "frozen": facts["frozen"], "look": facts.get("look"),
            "columns": {c["name"]: {"width": c["width"], "hidden": c["hidden"], "marks": c["marks"]} for c in facts["columns"]}}


def remember(state, facts, spec, cand, level, request, theme, headings):
    """After a change: what the page looks like now, and why."""
    state["columns"] = {n: s for n, s in spec["columns"].items()}
    state["settles"] = facts["settles"]
    old = state["layout"]
    state["layout"] = {"group": cand["group"] or old.get("group"), "lift": cand["lift"] or old.get("lift") or [], "order": [c["name"] for c in facts["columns"]],
                       "hidden": [c["name"] for c in facts["columns"] if c["hidden"]], "sort": cand["sort"] or old.get("sort") or [],
                       "looks": theme, "title": facts["above"][:1], "headings": headings or old.get("headings") or [], "reader": spec.get("reader_task", "")[:200]}
    state["seen"] = seen(facts)
    state["history"] = (state["history"] + [{"at": round(time.time()), "request": request[:200], "level": level}])[-8:]


def tell(state):
    """The state in a few lines, for a model."""
    if not state["layout"]:
        return ""
    lay = state["layout"]
    lines = [f"- grouped by {lay['group']}" if lay.get("group") else "- not grouped"]
    if lay.get("hidden"):
        lines.append(f"- out of sight: {', '.join(lay['hidden'])}")
    lines += [f"- approved by the person, keep: {a['what']} = {a['value']}" for a in state["approved"]]
    lines += [f"- set by hand, leave alone: {p['what']}{' ' + ', '.join(p['value']) if p.get('value') else ''}" for p in state["protected"]]
    lines += [f"- earlier request ({h['level']}): {h['request']}" for h in state["history"][-3:]]
    return "\n".join(lines)
