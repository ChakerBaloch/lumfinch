"""Runs a small program that a model wrote, without trusting it.

The program gets a copy of one page and a short list of functions (program.md). It runs in its own process, with no
secrets in its environment, limited time and memory, and only the syntax and names allowed below. All it can produce
is a list of steps. edits.py then compiles, applies and verifies those steps like any other edit, within `allow`:
the kinds of change that were permitted before the program's author had seen any data.
"""
import ast
import datetime
import json
import re
import resource
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edits  # noqa: E402
from design import letter  # noqa: E402

MAX_STEPS = 600
SECONDS = 10
KINDS = {"blank_rows": "add or remove blank rows", "new_entries": "add entries", "remove": "remove entries", "order": "move or sort rows",
         "values": "change what is in cells", "formulas": "add formulas", "looks": "change looks", "columns": "add, rename or hide columns",
         "choices": "lists to choose from and boxes to tick"}
KIND_OF = {"insert_rows": "blank_rows", "remove_blank_rows": "blank_rows", "space_groups": "blank_rows", "add_entry": "new_entries",
           "delete_rows": "remove", "sort": "order", "move_row": "order", "set_values": "values", "replace_text": "values", "set_cell": "values",
           "add_column": "columns", "rename_column": "columns", "hide_columns": "columns", "rename_page": "columns",
           "dropdown": "choices", "checkboxes": "choices"}      # the rest are looks
NODES = tuple(getattr(ast, n) for n in """Module Expr Assign AugAssign For While If IfExp Break Continue Pass FunctionDef Return Lambda arguments arg
    Call keyword Name Load Store Constant JoinedStr FormattedValue List Tuple Dict Set Subscript Slice Attribute Starred Compare BoolOp BinOp UnaryOp
    And Or Not Add Sub Mult Div FloorDiv Mod USub UAdd Eq NotEq Lt LtE Gt GtE In NotIn Is IsNot
    ListComp SetComp DictComp GeneratorExp comprehension""".split())
if hasattr(ast, "Index"):       # Python 3.8 and earlier wrap subscripts
    NODES += (ast.Index,)
ROW = {"kind", "above", "below", "heading", "number", "number_in", "minutes", "date", "has", "insert_above", "insert_below", "add_below", "add_above",
       "delete", "move_above", "move_below", "style", "formula", "cell"}
ATTRIBUTES = ROW | {"rows", "entries", "headings", "columns", "do"} | set(
    "lower upper title strip lstrip rstrip split splitlines join replace startswith endswith find count isdigit isalpha casefold capitalize zfill partition "
    "append extend insert pop remove index sort reverse copy get keys values items update setdefault add discard union intersection difference "
    "year month day weekday isoweekday isoformat days".split())
BUILTINS = {f.__name__: f for f in (len, range, min, max, sum, sorted, enumerate, zip, any, all, abs, round, int, float, str, bool, list, dict, set,
                                    tuple, reversed, next, iter, map, filter, isinstance)}
# Functions that can carry what is in the sheet to another place, or hide such a function in text. A name without a bracket counts too:
# LAMBDA(f, f(...))(IMAGE) calls it all the same. AI alone may be the column AI.
OUTSIDE = re.compile(r"\b(?:(?:IMPORT(?:DATA|FEED|HTML|RANGE|XML)|IMAGE|HYPERLINK|GOOGLEFINANCE|GOOGLETRANSLATE|WEBSERVICE|QUERY|INDIRECT|GEMINI)\b(?!\s*!)|(?:IMPORT\w*|AI)\s*\()", re.I)
QUOTED = re.compile(r"\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'")     # texts, and names of pages


def outside(formula):
    """Whether a formula could send data elsewhere."""
    return bool(OUTSIDE.search(QUOTED.sub('""', str(formula))))


def formulas(x):
    """Every text in a design or request that Google could take for a formula."""
    if isinstance(x, dict):
        x = list(x.values())
    if isinstance(x, (list, tuple)):
        return [f for v in x for f in formulas(v)]
    return [x] if isinstance(x, str) and x.lstrip().startswith("=") else []


class ProgramError(Exception):
    """Something its author can put right."""


class Stop(Exception):
    pass


# --- What the program sees ------------------------------------------------

class Row:
    __slots__ = ("_page", "_cells")

    def __init__(self, page, cells):
        self._page, self._cells = page, cells

    def __eq__(self, other):
        return isinstance(other, Row) and other._cells is self._cells

    def __hash__(self):
        return id(self._cells)

    def _at(self):
        for i, cells in enumerate(self._page._data.rows):
            if cells is self._cells:
                return i
        raise ProgramError("this row was deleted earlier in the program")

    def _look(self, column):
        r = self._at()
        return self._page._data.cell(r, self._page._column(column))

    number = property(lambda self: self._at() + 1)
    kind = property(lambda self: {"data": "entry", "group": "heading"}.get(self._page._data.kind(self._at()), self._page._data.kind(self._at())))

    def _near(self, step):
        i = self._at() + step
        return Row(self._page, self._page._row(i)) if self._page._data.head < i <= self._page._data.last() else None

    above = property(lambda self: self._near(-1))
    below = property(lambda self: self._near(1))

    @property
    def heading(self):
        for i in range(self._at() - 1, self._page._data.head, -1):
            if self._page._data.kind(i) == "group":
                return Row(self._page, self._page._row(i))
        return None

    def __getitem__(self, column):
        text = self._look(column)["t"].strip()
        if not text and self.kind == "heading":     # a heading spans the page, wherever its text happens to be
            text = next((x["t"].strip() for x in self._cells if x["t"].strip()), "")
        return text

    def __setitem__(self, column, value):
        if value is None or isinstance(value, bool):
            value = {None: "", True: "TRUE", False: "FALSE"}[value]
        if isinstance(value, datetime.date):
            value = value.isoformat()
        name = self._page._name(column)
        if str(value).startswith("="):
            raise ProgramError("use row.formula(column, text) for formulas")
        if self[name] != str(value).strip():
            self._page._step("set_cell", row=self.number, column=name, value=value if isinstance(value, (int, float)) else str(value))

    def number_in(self, column):
        return edits.as_number(self._look(column))

    def minutes(self, column):
        return edits.as_minutes(self._look(column))

    def date(self, column):
        return edits.as_date(self._look(column))

    def has(self, word):
        return any(edits.fold(word) in edits.fold(x["t"]) for x in self._cells)

    def insert_above(self, n=1):
        self._page._step("insert_rows", row=self.number, count=n, side="above")
        return Row(self._page, self._page._row(self._at() - 1))

    def insert_below(self, n=1):
        self._page._step("insert_rows", row=self.number, count=n, side="below")
        return Row(self._page, self._page._row(self._at() + 1))

    def _add(self, values, after):
        values = {self._page._name(k): v.isoformat() if isinstance(v, datetime.date) else v for k, v in values.items()}
        self._page._step("add_entry", values=values, after=after)
        return Row(self._page, self._page._row(after))

    def add_below(self, values):
        return self._add(values, self.number)

    def add_above(self, values):
        return self._add(values, self.number - 1)

    def delete(self):
        self._page._step("delete_rows", rows={"numbers": [self.number]})

    def move_above(self, other):
        self._page._step("move_row", row=self.number, before=other.number)

    def move_below(self, other):
        self._page._step("move_row", row=self.number, before=other.number + 1)

    def style(self, columns=None, **look):
        columns = [columns] if isinstance(columns, str) else columns
        self._page._step("style", rows={"numbers": [self.number]}, columns=columns and [self._page._name(c) for c in columns], **look)

    def formula(self, column, text):
        self._page._step("set_cell", row=self.number, column=self._page._name(column), value=str(text), formula=True)

    def cell(self, column):
        return f"{letter(self._page._column(column))}{self.number}"


class PageView:
    __slots__ = ("_edit", "_data", "_steps")

    def __init__(self, raw):
        self._data, self._steps = edits.Page(raw), []
        self._edit = edits.Edit(self._data)

    def _row(self, i):
        self._data.cell(i, 0)
        return self._data.rows[i]

    def _column(self, name):
        try:
            return self._data.column(name)
        except edits.EditError:
            raise ProgramError(f"there is no column {name!r}; the columns are {self._data.names()}")

    def _name(self, name):
        return self._data.names()[self._column(name)]

    def _step(self, op, **args):
        if len(self._steps) >= MAX_STEPS:
            raise ProgramError("too many changes")
        step = {"op": op, "args": {k: v for k, v in args.items() if v is not None}}
        self._edit.do(step)
        self._steps.append(step)

    def _of(self, *kinds):
        return [Row(self, self._row(i)) for i in range(self._data.head + 1, self._data.last() + 1) if not kinds or self._data.kind(i) in kinds]

    rows = property(lambda self: self._of())
    entries = property(lambda self: self._of("data"))
    headings = property(lambda self: self._of("group"))
    columns = property(lambda self: self._data.names())

    def do(self, op, **args):
        self._step(op, **args)


# --- Checking and running it ----------------------------------------------

def validate(code):
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ProgramError(f"line {e.lineno}: {e.msg}")
    for node in ast.walk(tree):
        line = f"line {getattr(node, 'lineno', '?')}: "
        if not isinstance(node, NODES):
            raise ProgramError(f"{line}{type(node).__name__} is not available")
        if isinstance(node, ast.Attribute):
            if node.attr not in ATTRIBUTES:
                raise ProgramError(f"{line}.{node.attr} is not available")
            if not isinstance(node.ctx, ast.Load):
                raise ProgramError(f"{line}.{node.attr} cannot be set")
        names = [node.id] if isinstance(node, ast.Name) else [node.name] if isinstance(node, ast.FunctionDef) else \
            [node.arg] if isinstance(node, (ast.arg, ast.keyword)) and node.arg else []
        if any(n.startswith("_") and n != "_" for n in names):
            raise ProgramError(f"{line}names cannot start with an underscore")
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise ProgramError(f"{line}decorators are not available")
        if isinstance(node, ast.Constant) and isinstance(node.value, (bytes, complex)):
            raise ProgramError(f"{line}that kind of value is not available")
    return compile(tree, "program", "exec")


def execute(raw, code):
    """In the separate process: run the program and return what it asked for."""
    out, checks = {"steps": [], "notes": []}, []
    page = PageView(raw)

    def stop(key):
        def f(text):
            out[key] = str(text)
            raise Stop
        return f

    def check(condition, message="a check failed"):
        checks.append((condition, message))

    names = {**BUILTINS, "page": page, "check": check, "note": lambda text: out["notes"].append(str(text)[:300]),
             "answer": stop("answer"), "ask": stop("ask"), "nothing": stop("nothing"), "today": datetime.date.today,
             "days": lambda n: datetime.timedelta(days=n), "clock": edits.clock}
    try:
        exec(validate(code), {"__builtins__": {}, **names})
    except Stop:
        pass
    except MemoryError:
        return {"error": "the program took too long or used too much memory"}
    except Exception as e:
        at, tb = "", e.__traceback__
        while tb:
            at, tb = (f"line {tb.tb_lineno}: " if tb.tb_frame.f_code.co_filename == "program" else at), tb.tb_next
        return {"error": f"{at}{'' if isinstance(e, ProgramError) else 'not possible: ' if isinstance(e, edits.EditError) else type(e).__name__ + ': '}{e}"}
    failed = [str(m) for ok, m in checks if not ok]
    if failed:
        return {"error": "a check at the end failed: " + "; ".join(failed)}
    out["steps"] = page._steps
    if not (page._steps or {"answer", "ask", "nothing"} & set(out)):
        return {"error": "the program changed nothing; if nothing needs changing, call nothing(reason)"}
    return out


def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (512 * 2**20, 512 * 2**20))
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))


def run(raw, code):
    """Run `code` on a copy of the page. Raises ProgramError with a reason its author can act on."""
    validate(code)
    try:
        r = subprocess.run([sys.executable, "-I", "-S", str(Path(__file__).resolve())], input=json.dumps({"page": raw, "code": code}), text=True,
                           capture_output=True, timeout=SECONDS + 5, env={}, cwd="/", preexec_fn=limits)
        out = json.loads(r.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        raise ProgramError("the program took too long or used too much memory")
    if out.get("error"):
        raise ProgramError(out["error"])
    return out


def permitted(steps, allow, columns, raw):
    """Hold the steps against what was allowed beforehand. Raises edits.EditError if they go further."""
    page, known = edits.Page(raw), {edits.fold(c) for c in columns}
    kept = list(page.rows)      # holds on to the rows, so that no new row can get the identity of an old one
    old = {id(r) for r in kept}
    added = set()               # columns this program made itself
    edit = edits.Edit(page)
    for s in steps:
        op, args = s["op"], s["args"]
        kind = "formulas" if args.get("formula") else KIND_OF.get(op, "looks")
        new = op == "set_cell" and (id(page.rows[args["row"] - 1]) not in old if args["row"] <= len(page.rows) else True)
        if op == "delete_rows" and all(page.kind(int(n) - 1) == "blank" for n in args.get("rows", {}).get("numbers", [])or[1]) and "numbers" in args["rows"]:
            kind = "blank_rows"
        touched = []
        if op in ("set_cell", "set_values", "replace_text"):
            wanted = [args["column"]] if "column" in args else args.get("columns")
            touched = [edits.fold(page.names()[c]) for c in edit.columns(wanted)]
        own = bool(touched) and set(touched) <= added
        if not (kind in allow or new and {"new_entries", "blank_rows"} & set(allow) or own and "columns" in allow):
            raise edits.EditError(f"the request does not call for this: {KINDS[kind]}")
        if kind == "values" and not new:
            beyond = [c for c in touched if c not in known | added]
            if beyond:
                raise edits.EditError(f"the request does not call for changing {', '.join(beyond)}")
        if op == "set_cell" and args.get("formula") and outside(args["value"]):
            raise edits.EditError("that formula could send data elsewhere")
        before = edits.fold(page.names()[page.column(args["column"])]) if op == "rename_column" and "column" in args else None
        edit.do(s)
        if op == "add_column":
            added.add(edits.fold(args["name"]))
        elif before is not None:        # under its new name, a column keeps the limits it had
            for group in (known, added):
                if before in group:
                    group.remove(before)
                    group.add(edits.fold(args["name"]))
    return edit


def overwritten(steps, raw):
    """How many cells that hold something would get other contents."""
    edit = edits.Edit(edits.Page(raw))
    for s in steps:
        edit.do(s)
    return len(edit.replaced)


def summary(steps, facts):
    """What was done, counted from the steps themselves."""
    n, columns, said = {}, {}, []
    for s, fact in zip(steps, facts):
        op, args = s["op"], s["args"]
        if op == "set_cell":
            columns.setdefault(args["column"], set()).add(args["row"])
        elif op in ("insert_rows", "add_entry", "delete_rows", "move_row", "style"):
            n[op] = n.get(op, 0) + args.get("count", len(args.get("rows", {}).get("numbers", [])) or 1 if isinstance(args.get("rows", {}), dict) else 1)
        else:
            said.append(fact)
    words = {"insert_rows": ("added", "blank row"), "add_entry": ("added", "new entry"), "delete_rows": ("removed", "row"),
             "move_row": ("moved", "row"), "style": ("changed the look of", "row")}
    plural = {"new entry": "new entries"}
    out = [f"{words[k][0]} {v} {words[k][1] if v == 1 else plural.get(words[k][1], words[k][1] + 's')}" for k, v in n.items()]
    out += [f"filled in or changed {c} in {len(r)} row{'s' * (len(r) != 1)}" for c, r in columns.items()]
    return out + said


if __name__ == "__main__":
    job = json.load(sys.stdin)
    print(json.dumps(execute(job["page"], job["code"])))
