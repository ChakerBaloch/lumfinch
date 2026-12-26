import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

AGENT = str(Path(__file__).resolve().parent.parent / "agent")
sys.path.insert(0, AGENT)
from learning import Learning  # noqa: E402


def item(**kw):
    return {"action": "learn", "id": 0, "topic": "text size", "rule": "Use large letters.", "words": "big letters",
            "scope": "always", "sure": True, **kw}


class LearningTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "learning.db"
        self.me = Learning(self.path, "me", "sheet-1")

    def rules(self, who=None):
        return [m["rule"] for m in (who or self.me).known()]

    def test_only_the_persons_own_words_teach(self):
        said = ["Please use BIG letters, thanks"]
        self.assertIsNone(self.me.apply(item(words="tiny letters"), said))
        self.assertIsNone(self.me.apply(item(words=""), said))
        self.assertIsNone(self.me.apply(item(words="etters"), said))      # part of a word is no quote
        self.assertEqual(self.rules(), [])
        self.assertIn("I will remember", self.me.apply(item(), said))
        self.assertEqual(self.rules(), ["Use large letters."])

    def test_private_details_are_refused(self):
        for rule in ("Call 555-010-2345 first", "Send it to ann@example.com", "The password is tulip"):
            self.assertIsNone(self.me.apply(item(rule=rule), ["big letters"]))

    def test_changed_mind_replaces_and_forget_erases_all_of_it(self):
        self.me.apply(item(), ["big letters"])
        self.me.back_up()
        self.assertIn("Changed", self.me.apply(item(rule="Use normal letters.", words="normal is fine"), ["normal is fine now"]))
        self.assertEqual(self.rules(), ["Use normal letters."])
        self.assertEqual(self.me.forget(self.me.known()[0]["id"]), "Use normal letters.")
        for f in self.path.parent.iterdir():
            self.assertNotIn(b"large letters", f.read_bytes(), f.name)
            self.assertNotIn(b"normal", f.read_bytes(), f.name)

    def test_a_page_has_its_own_wishes(self):
        self.me.page = 5
        self.me.apply(item(topic="order", rule="Newest first.", words="newest", scope="this_page"), ["newest on top"])
        self.assertIn("this page only", self.me.brief("x"))
        self.me.page = 6
        self.assertEqual((self.me.brief("x"), len(self.me.known(every_page=True))), ("", 1))

    def test_people_and_sheets_are_kept_apart(self):
        self.me.apply(item(), ["big letters"])
        self.me.apply(item(topic="order", rule="Newest first.", words="newest", scope="this_sheet"), ["newest on top"])
        self.assertEqual(self.rules(Learning(self.path, "you", "sheet-1")), [])
        self.assertEqual(self.rules(Learning(self.path, "me", "sheet-2")), ["Use large letters."])
        self.assertIsNone(Learning(self.path, "you").forget(1))
        Learning(self.path, "you").forget_everything()
        self.assertEqual(len(self.rules()), 2)

    def test_recall_is_small_and_relevant(self):
        for i in range(60):
            self.me.apply(item(topic=f"thing {i}", rule=f"Rule number {i}."), ["big letters"])
        self.me.apply(item(topic="invoices", rule="Invoices are sorted by customer."), ["big letters"])
        found = self.me.recall("sort my invoices")
        self.assertEqual(len(found), 20)
        self.assertEqual(found[0]["topic"], "invoices")

    def test_damaged_file_is_restored_from_backup(self):
        self.me.apply(item(), ["big letters"])
        self.me.back_up()
        self.me.db.close()
        self.path.write_bytes(b"garbage" * 500)
        self.assertEqual(self.rules(Learning(self.path, "me")), ["Use large letters."])

    def test_sudden_kill_loses_nothing_that_was_confirmed(self):
        code = (f"import sys, time; sys.path.insert(0, {AGENT!r})\nfrom learning import Learning\nm = Learning({str(self.path)!r}, sys.argv[1])\n"
                "for i in range(100000):\n m.apply(dict(action='learn', id=0, topic=f't {i}', rule=f'r {i}', words='yes', scope='always', sure=True), ['yes'])\n"
                " print(i, flush=True)\n time.sleep(0.005)\n")   # like people, not a tight loop: SQLite does not queue fairly
        procs = [subprocess.Popen([sys.executable, "-c", code, f"p{n}"], stdout=subprocess.PIPE, text=True) for n in range(4)]
        time.sleep(2)
        for p in procs:
            os.kill(p.pid, signal.SIGKILL)
        for n, p in enumerate(procs):
            confirmed = [int(x) for x in p.communicate()[0].split("\n")[:-1]]
            self.assertTrue(confirmed)
            kept = {m["topic"] for m in Learning(self.path, f"p{n}").known()}
            self.assertEqual([i for i in confirmed if f"t {i}" not in kept], [])
        self.assertEqual(self.me.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
