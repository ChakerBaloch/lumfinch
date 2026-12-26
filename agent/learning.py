"""What the agent has learned about each person, and the proof for it.

Rules this module enforces, whatever the model says:
- Nothing is learned without a quote that really is in the person's own messages.
- One current answer per person, place and topic; a new one replaces the old one, which stays as history.
- What was learned and why is saved in one transaction: both or neither.
- Forgetting erases, including history and backups.
"""
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ALWAYS = ""             # place: every sheet; otherwise the sheet's id
MAX_RECALL = 20         # keeps every prompt small, however much is known
KEEP_BACKUPS = 7
PRIVATE = re.compile(r"\d[\d -]{6,}\d|\S+@\S+\.\S+|passwor[dt]|passcode|\bpin\b", re.I)
SCHEMA = """
CREATE TABLE IF NOT EXISTS memory (
  id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT NOT NULL, place TEXT NOT NULL, topic TEXT NOT NULL,
  rule TEXT NOT NULL, words TEXT NOT NULL, strength INTEGER NOT NULL, current INTEGER NOT NULL DEFAULT 1,
  replaced_by INTEGER, created REAL NOT NULL, updated REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_answer ON memory(person, place, topic) WHERE current = 1;
CREATE INDEX IF NOT EXISTS by_person ON memory(person, current, place);
CREATE TABLE IF NOT EXISTS event (
  id INTEGER PRIMARY KEY AUTOINCREMENT, person TEXT NOT NULL, at REAL NOT NULL, kind TEXT NOT NULL,
  memory INTEGER, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS event_person ON event(person, kind);
"""


def plain(text):
    return " ".join(re.sub(r"[^\w]+", " ", str(text).casefold()).split())


def words_of(text):
    return {w for w in plain(text).split() if len(w) > 3}


class Learning:
    def __init__(self, path, person="me", place=ALWAYS):
        self.path, self.person, self.place = Path(path), person, place
        try:
            self.db = self.open()
        except sqlite3.DatabaseError:       # damaged file: set it aside and use the newest good backup
            self.path.replace(self.path.with_suffix(".damaged"))
            for copy in reversed(self.backups()):
                try:
                    with sqlite3.connect(copy) as good, sqlite3.connect(self.path) as new:
                        good.backup(new)
                    break
                except sqlite3.DatabaseError:
                    self.path.unlink(missing_ok=True)
            self.db = self.open()

    def open(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous = FULL")         # on disk before we say "I'll remember"
        db.execute("PRAGMA secure_delete = ON")         # forgotten text is overwritten
        db.executescript(SCHEMA)
        return db

    @contextmanager
    def saving(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def note(self, kind, memory=None, **data):
        self.db.execute("INSERT INTO event(person, at, kind, memory, data) VALUES (?,?,?,?,?)",
                        (self.person, time.time(), kind, memory, json.dumps(data, ensure_ascii=False)))

    def mine(self, id_):
        return self.db.execute("SELECT * FROM memory WHERE id = ? AND person = ? AND current = 1", (id_, self.person)).fetchone()

    # --- learning ---

    def apply(self, item, said):
        """Carry out one proposal from the model. Returns a sentence for the person, or None if refused."""
        quote, spoken = plain(item.get("words", "")), [f" {plain(s)} " for s in said]
        if len(quote) < 3 or not any(f" {quote} " in s for s in spoken):
            return None
        old = self.mine(item.get("id") or 0)
        if item["action"] == "forget":
            return f"Forgotten: {self.forget(old['id'])}" if old else None
        if item["action"] == "confirm":
            if not old:
                return None
            with self.saving():
                self.db.execute("UPDATE memory SET strength = strength + 1, updated = ? WHERE id = ?", (time.time(), old["id"]))
                self.note("confirmed", old["id"], words=item["words"])
            return None
        rule, topic = item["rule"].strip()[:300], plain(item["topic"])[:60]
        if not rule or not topic or PRIVATE.search(rule) or PRIVATE.search(item["words"]):
            return None
        scope = item.get("scope")
        if not item.get("sure") and scope == "always":      # a guess from one complaint does not reach beyond the page it was about
            scope = "this_page"
        place = {"this_sheet": self.place, "this_page": self.page_place()}.get(scope, ALWAYS)
        with self.saving():
            same = self.db.execute("SELECT * FROM memory WHERE person=? AND place=? AND topic=? AND current=1",
                                   (self.person, place, topic)).fetchone()
            replaced = {m["id"]: m for m in (old, same) if m}
            if any(plain(m["rule"]) == plain(rule) and m["place"] == place for m in replaced.values()):
                return None     # already known
            for id_ in replaced:
                self.db.execute("UPDATE memory SET current = 0, updated = ? WHERE id = ?", (time.time(), id_))
            new = self.db.execute("INSERT INTO memory(person, place, topic, rule, words, strength, created, updated) "
                                  "VALUES (?,?,?,?,?,?,?,?)", (self.person, place, topic, rule, item["words"][:300],
                                                               2 if item.get("sure") else 1, time.time(), time.time())).lastrowid
            for id_ in replaced:
                self.db.execute("UPDATE memory SET replaced_by = ? WHERE id = ?", (new, id_))
            self.note("learned", new, replaced=list(replaced))
        return f"{'Changed' if replaced else 'I will remember'}: {rule}"

    def misread(self, asked, understood, said):
        """Keep a misunderstanding, so that it can become a test."""
        with self.saving():
            self.note("misread", asked=asked, understood=understood, said=said)

    def misreads(self):
        return [json.loads(r["data"]) for r in self.db.execute(
            "SELECT data FROM event WHERE person = ? AND kind = 'misread' ORDER BY id", (self.person,))]

    # --- remembering ---

    page = None         # id of the page now being worked on

    def page_place(self):
        return f"{self.place}#{self.page}" if self.page is not None else self.place

    def known(self, every_page=False):
        """What holds here: for this person, this sheet and this page. `every_page` lists the other pages too."""
        return [m for m in self.db.execute("SELECT * FROM memory WHERE person = ? AND current = 1 ORDER BY id", (self.person,))
                if m["place"] in (ALWAYS, self.place, self.page_place()) or every_page and m["place"].startswith(self.place + "#")]

    def recall(self, request):
        """The few things most likely to matter now: about this sheet, on this subject, often confirmed."""
        about, now = words_of(request), time.time()

        def score(m):
            age = (now - m["updated"]) / 86400
            return (3 * len(about & words_of(m["rule"] + " " + m["topic"])) + min(m["strength"], 5)
                    + 2 * (m["place"] != ALWAYS) + 1 / (1 + age / 90))
        return sorted(self.known(), key=score, reverse=True)[:MAX_RECALL]

    def brief(self, request):
        return "\n".join(f"- [{m['id']}] ({m['topic']}{', this page only' if '#' in m['place'] else ', this sheet only' if m['place'] else ''}"
                         f"{'' if m['strength'] > 1 else ', a guess from one remark'}) {m['rule']}" for m in self.recall(request))

    # --- forgetting ---

    def forget(self, id_):
        m = self.mine(id_)
        if not m:
            return None
        with self.saving():
            chain, wave = {id_}, {id_}
            while wave:     # everything it replaced goes too
                marks = ",".join("?" * len(wave))
                wave = {r["id"] for r in self.db.execute(f"SELECT id FROM memory WHERE replaced_by IN ({marks})", tuple(wave))} - chain
                chain |= wave
            for i in chain:
                self.db.execute("DELETE FROM event WHERE memory = ?", (i,))
                self.db.execute("DELETE FROM memory WHERE id = ?", (i,))
        self.back_up(fresh=True)
        return m["rule"]

    def forget_everything(self):
        with self.saving():
            for table in ("event", "memory"):
                self.db.execute(f"DELETE FROM {table} WHERE person = ?", (self.person,))
        self.back_up(fresh=True)

    # --- backups ---

    def backups(self):
        return sorted(self.path.parent.glob(f"{self.path.stem}-backup-*.db"))

    def back_up(self, fresh=False):
        """One consistent copy a day; `fresh` also removes older copies, so that forgetting is complete."""
        target = self.path.parent / f"{self.path.stem}-backup-{time.strftime('%Y%m%d')}.db"
        if target.exists() and not fresh:
            return
        part = target.with_suffix(".part")
        part.unlink(missing_ok=True)
        copy = sqlite3.connect(part)
        self.db.backup(copy)
        copy.close()
        part.replace(target)
        for old in self.backups()[:-1] if fresh else self.backups()[:-KEEP_BACKUPS]:
            old.unlink()
        if fresh:
            self.path.with_suffix(".damaged").unlink(missing_ok=True)
