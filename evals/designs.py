"""Measures designs on temporary pages of the connected spreadsheet. The pages are always removed again.

  designs.py dev|first|sealed [case...] [--variant new|no-ranking|review|old] [--out FILE]

The same file runs inside the old version of the program (--variant old), so both start from identical pages and are judged by the same code.
Judged by code: every entry kept and still together, nothing beyond the request, other pages untouched, nothing cut off, the asked result visible.
"""
import argparse
import contextlib
import io
import json
import os
import random
import re
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("APP", "/app"))
sys.path[:0] = [str(HERE), str(ROOT / "agent"), str(ROOT / "tools")]
import agent  # noqa: E402
import design_cases  # noqa: E402
import edits  # noqa: E402
import models  # noqa: E402
import review  # noqa: E402
import sheet  # noqa: E402

FIELDS = ("sheets(properties,merges,protectedRanges(range,warningOnly),conditionalFormats,basicFilter.range,charts.chartId,tables(tableId,range),"
          "data(rowData.values(userEnteredValue,effectiveValue,formattedValue,userEnteredFormat,dataValidation,"
          "effectiveFormat(numberFormat.type,wrapStrategy,backgroundColor,textFormat(bold,fontSize))),columnMetadata(pixelSize,hiddenByUser)))")


if not hasattr(sheet, "WAITS"):     # the old version gave up when Google was busy; that is not what is measured here
    once = sheet.Sheet.call

    def patient(self, *a, **kw):
        for wait in (10, 25, 40, 0):
            try:
                return once(self, *a, **kw)
            except sheet.SheetError as e:
                if "returned 429" not in str(e) or not wait:
                    raise
                time.sleep(wait)
    sheet.Sheet.call = patient


def ids(x):
    """Comparable forms of a cell: its text and its number."""
    n = (x.get("effectiveValue") or {}).get("numberValue")
    t = edits.fold(x.get("formattedValue", ""))
    return {t} | ({round(n, 6)} if n is not None else set())


def plain(s, tab):
    return s.call("GET", f"/values/{sheet.quote(chr(39) + tab + chr(39), safe='')}", params={"valueRenderOption": "UNFORMATTED_VALUE"}).get("values", []) if tab else None


def cells(raw):
    return [[c for c in r.get("values", [])] for r in ((raw.get("data") or [{}])[0].get("rowData") or [])]


def look(s, title):
    return s.call("GET", params={"ranges": sheet.design.quoted(title), "includeGridData": "true", "fields": FIELDS})["sheets"][0]


def kept(before, afters):
    """Entries that can no longer be read in full: in one line, or said in the heading or the lines above the list."""
    p = edits.Page(before)
    rows = cells(before)
    names = p.names()
    lost = []
    pages = []
    for raw in afters:
        q, body = edits.Page(raw), cells(raw)
        above, head = set(), set()
        lines = []
        for r, row in enumerate(body):
            texts = [ids(x) - {""} for x in row]
            kind = q.kind(r) if r <= q.last() else "blank"
            if kind == "title":
                above |= {str(t) for v in texts for t in v}
            elif kind == "group":
                head = {str(t) for v in texts for t in v}
            else:
                lines.append(([v for v in texts if v], head | above))
        pages.append(lines)
    for r in p.of("data"):
        want = [(names[c], ids(x) - {""}) for c, x in enumerate(rows[r]) if ids(x) - {""} and x.get("userEnteredValue") != {"boolValue": False}]
        best = None
        for lines in pages:
            for own, around in lines:
                missing = [n for n, w in want if not any(w & v for v in own) and not any(str(t) in a for t in w for a in around)]
                if best is None or len(missing) < len(best):
                    best = missing
        if best is None or best:
            lost.append(f"row {r + 1}: {', '.join(best or ['everything'])}")
    return lost


def tinted(raw, column):
    """Whether different values of a column get different colors."""
    q = edits.Page(raw)
    try:
        c = q.column(column)
    except edits.EditError:
        return False
    rules = [f for f in raw.get("conditionalFormats", []) if any(g.get("startColumnIndex", 0) <= c < g.get("endColumnIndex", 999) for g in f.get("ranges", []))]
    body = cells(raw)
    fills = {json.dumps(body[r][c].get("effectiveFormat", {}).get("backgroundColor", {}), sort_keys=True) for r in q.of("data") if c < len(body[r])}
    return len(rules) >= 2 or len(rules) == 1 and "booleanRule" in rules[0] or len(fills) > 1


def judge(case, before, afters, main, also_before, also_after, others_same):
    q, wrong = edits.Page(main), []
    lost = kept(before, afters)
    if lost:
        wrong.append(f"entries not complete: {lost[0]} ({len(lost)} in all)")
    if also_before != also_after:
        wrong.append(f"results on another page changed: {also_before} -> {also_after}")
    if not others_same:
        wrong.append("other pages changed")
    old, body = cells(before), cells(main)
    texts = lambda g: [[x.get("formattedValue", "") for x in r] for r in g if any(x.get("formattedValue") for x in r)]      # noqa: E731
    valid = any("dataValidation" in x for r in body for x in r)
    if case["most"] == "visual":
        if texts(old) != texts(body) and [[t for t in r if t] for r in texts(old)] != [[t for t in r if t] for r in texts(body)]:
            wrong.append("moved or changed contents, which was not asked")
        if len(afters) > 1:
            wrong.append("made another page, which was not asked")
    if case["most"] != "redesign" and valid:
        wrong.append("added lists to choose from, which was not asked")
    errors = [f for f in review.audit(review.Grid(main)) if f["level"] == "error" or f["level"] == "fix" and "cut off" in f["problem"]]
    meta = (main.get("data") or [{}])[0].get("columnMetadata") or []
    if errors:
        wrong.append(f"cannot be read well: {errors[0]['where']}: {errors[0]['problem']}")
    width = sum(m.get("pixelSize", 100) for m in meta[:q.ncols] if not m.get("hiddenByUser"))
    if width > 1500:
        wrong.append(f"much wider than a screen ({width} pixels)")
    if case["group"]:
        heads = [edits.fold(q.rows[r][0]["t"]) for r in q.of("group")]
        p = edits.Page(before)
        wanted = [{edits.fold(p.cell(r, p.column(g))["t"]) for r in p.of("data")} for g in case["group"]]
        if not any(all(any(v in h for h in heads) for v in w) for w in wanted):
            wrong.append(f"not grouped by {' or '.join(case['group'])}")
    if case["see"] and not any(tinted(main, c) for c in case["see"]):
        wrong.append(f"{' or '.join(case['see'])} does not stand out")
    size = [x.get("effectiveFormat", {}).get("textFormat", {}).get("fontSize", 10) for r in q.of("data") for x in body[r] if x.get("formattedValue")]
    if case["most"] in ("visual", "redesign") and (case["name"] in ("homework", "garden") or case.get("bigger")) and (not size or sorted(size)[len(size) // 2] < 11):
        wrong.append("letters are not larger")
    if not (main["properties"]["gridProperties"].get("frozenRowCount") or q.head > 7):
        wrong.append("column names do not stay in view")
    return wrong


def run(name, case, variant, folder, saved=None):
    s, tag = sheet.connect(), f"zz test {name} {random.randrange(10**5)}"
    sid = random.randrange(10**6, 2**31 - 1)
    rows, width = case["rows"], max(map(len, case["rows"]))
    out = {"case": name, "variant": variant}
    before_all = {t["tab"] for t in s.info()["tabs"]}
    mine = [tag]
    try:
        s.call("POST", ":batchUpdate", json={"requests": [
            {"addSheet": {"properties": {"title": tag, "sheetId": sid, "gridProperties": {"rowCount": len(rows) + 20, "columnCount": width}}}},
            {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": min(i for i, r in enumerate(rows) if len(r) > 2), "endRowIndex": min(i for i, r in enumerate(rows) if len(r) > 2) + 1},
                            "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}}, "fields": "userEnteredFormat.textFormat.bold"}}]})
        s.write(f"'{tag}'!A1", rows)
        also = tag + " sums"
        if case.get("also"):
            mine.append(also)
            s.add_tab(also)
            s.write(f"'{also}'!A1", [[str(c).replace("{}", f"'{tag}'!") for c in r] for r in case["also"]])
        else:
            also = None
        before, also_before = look(s, tag), plain(s, also)
        ws = Path(tempfile.mkdtemp())
        session = agent.Session(ws, models.find(os.environ.get("EVAL_AI", "chatgpt")), chat=True)
        asked = []
        agent.ask = lambda q: asked.append(q) or None
        if variant != "old":
            session.review = "always" if variant == "review" else session.review
            session.desk(tag)
            session.studio.ranking, session.studio.always_review = variant != "no-ranking", variant == "review"
        told, start = io.StringIO(), time.time()
        with contextlib.redirect_stdout(told):
            if saved:       # the same specification again, so that only one part of the program differs
                spec = {**saved["spec"], "columns": [{"name": n, "role": c["role"], "importance": c["importance"], "tones": [
                    {"value": v, "tone": t} for v, t in c["tones"].items()]} for n, c in saved["spec"]["columns"].items()]}
                real = session.studio.call
                session.studio.call = lambda p, i, schema, stage, image: (spec, "") if stage == "design" else real(p, i, schema, stage, image)
                (ws / ".agent").mkdir(exist_ok=True)
                (ws / ".agent/usage.jsonl").touch()
                agent.REQUEST = "eval"
                ok = session.studio.design(tag, case["request"], saved["trace"]["level"])
            else:
                ok = session.handle(f"On the page \"{tag}\": {case['request']}")
        out["seconds"] = round(time.time() - start, 1)
        out["said"] = told.getvalue()[-1500:]
        use = [json.loads(x) for x in (ws / ".agent/usage.jsonl").read_text().splitlines()]
        add = lambda k: sum(x.get(k) or 0 for x in use)     # noqa: E731
        out.update(finished=bool(ok), calls=add("calls"), new=add("input") - add("cached"), cached=add("cached"), output=add("output"), reasoning=add("reasoning"),
                   how=next((x["how"] for x in use if x.get("how")), "?"), stages=[x["stage"] for x in use if x["stage"] != "total"], questions=len(asked))
        tabs = [t for t in s.info()["tabs"]]
        # Only pages that carry this run's number, or that this agent itself says it made. Anything else belongs to someone.
        own = out["said"] + "".join(p.read_text() for p in (ws / ".agent").glob("journal.jsonl"))
        number = tag.split(" ")[-1]
        new_tabs = [t["tab"] for t in tabs if t["tab"] not in before_all and t["tab"] not in mine]
        made = [t for t in new_tabs if re.search(rf"\b{number}\b", t) or not t.startswith("zz test") and variant == "old" and t in own]
        out["not_mine"] = [t for t in new_tabs if t not in made and not t.startswith("zz test")]
        mine += made
        shown = [t for t in [tag] + [m for m in made if "(backup" not in m]]
        afters = [look(s, t) for t in shown]
        if variant != "old":
            out["trace"] = {k: session.studio.trace.get(k) for k in ("level", "layouts", "chosen", "why", "issues", "reviewed", "undone", "refused", "stopped")}
            out["left"] = session.stopped
            out["spec"] = session.studio.trace.get("spec")
        # If a new page was made, it is judged as the result.
        main = afters[-1] if len(afters) > 1 else afters[0]
        out["pages"] = len(shown)
        out["wrong"] = judge({**case, "name": name}, before, afters, main, also_before, plain(s, also), True)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            out["picture"] = s.render(shown[-1], str(folder / f"{name}-{variant}.png"))["images"][0]
        except Exception as e:
            out["picture"] = f"none ({type(e).__name__})"
    except Exception as e:
        out.setdefault("wrong", []).append(f"broke: {type(e).__name__}: {e}")
        out["left"] = f"{type(e).__name__}: {e}"
    finally:
        known = {t["tab"]: t["sheetId"] for t in s.info()["tabs"]}
        gone = [known[t] for t in mine if t in known and t not in before_all]
        gone += [i for t, i in known.items() if t not in before_all and re.search(rf"\b{tag.split(' ')[-1]}\b", t) and i not in gone]
        if gone:
            s.call("POST", ":batchUpdate", json={"requests": [{"deleteSheet": {"sheetId": i}} for i in gone]})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("set", choices=["dev", "first", "sealed"])
    p.add_argument("cases", nargs="*")
    p.add_argument("--variant", default="new")
    p.add_argument("--replay", help="results of an earlier run, whose specifications are used again")
    p.add_argument("--out", default="/workspace/.eval")
    a = p.parse_args()
    cases = getattr(design_cases, a.set.upper())
    folder = Path(a.out)
    old = {x["case"]: x for x in map(json.loads, open(a.replay))} if a.replay else {}
    for name in a.cases or cases:
        if a.replay and not old.get(name, {}).get("spec"):
            continue        # it was not made by the designer
        r = run(name, cases[name], a.variant, folder, old.get(name))
        with open(folder / f"{a.set}-{a.variant}.jsonl", "a") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{'ok   ' if not r['wrong'] else 'WRONG'} {name:<10}{a.variant:<11}{r.get('how', '?'):<12}{r.get('calls', 0):>3} calls {r.get('new', 0):>7,} new {r.get('cached', 0):>8,} cached "
              f"{r.get('output', 0):>6,} out {r.get('seconds', 0):>6}s {r.get('questions', 0)} asked  {'; '.join(r['wrong'])}", flush=True)


if __name__ == "__main__":
    main()
