"""Drives the real controller against a scripted stand-in for the codex command."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import agent  # noqa: E402

FAKE = '''#!/usr/bin/env python3
import json, os, sys, time
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
if a[:2] == ["login", "status"]:
    s = open(d + "/login").read()
    print(s, file=sys.stderr); sys.exit(0 if s.startswith("Logged in") else 1)
steps = json.load(open(d + "/steps"))
calls = d + "/calls"
n = len(open(calls).readlines()) if os.path.exists(calls) else 0
open(calls, "a").write(json.dumps({"args": a, "prompt": sys.stdin.read()}) + "\\n")
s = steps[n]
if s.get("sleep"): time.sleep(s["sleep"])
if s.get("fail"):
    print(json.dumps({"type": "turn.failed", "error": {"message": s["fail"]}})); sys.exit(1)
print(json.dumps({"type": "thread.started", "thread_id": "T1"}))
open(a[a.index("-o") + 1], "w").write(s.get("raw") or json.dumps(s))
'''


def report(**kw):
    return {"status": "continue", "summary": "s", "made_progress": True, "strategy": "plan A",
            "next_step": "n", "next_effort": "low", "lesson": "", "question": "", **kw}


class AgentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.ws = self.dir / "ws"
        self.ws.mkdir()
        exe = self.dir / "codex"
        exe.write_text(FAKE)
        exe.chmod(0o755)
        env = mock.patch.dict(os.environ, FAKE_DIR=str(self.dir),
                              PATH=f"{self.dir}:{os.environ['PATH']}")
        env.start()
        self.addCleanup(env.stop)

    def go(self, *steps, **kw):
        (self.dir / "steps").write_text(json.dumps(steps))
        with contextlib.redirect_stdout(io.StringIO()):
            ok = agent.run_goal("GOAL-X", self.ws, **kw)
        calls = [json.loads(x) for x in (self.dir / "calls").read_text().splitlines()]
        return ok, calls

    def effort(self, call):
        return call["args"][call["args"].index("--effort") + 1]

    def test_resumes_thread_and_uses_chosen_effort(self):
        ok, calls = self.go(report(next_effort="high"), report(status="done"))
        self.assertTrue(ok)
        self.assertNotIn("resume", calls[0]["args"])
        self.assertEqual(calls[1]["args"][:2], ["exec", "resume"])
        self.assertEqual(calls[1]["args"][-2:], ["T1", "-"])
        self.assertEqual(self.effort(calls[1]), "high")

    def test_stall_forces_new_strategy(self):
        stuck = report(made_progress=False)
        _, calls = self.go(stuck, stuck, report(status="done"))
        self.assertIn("fundamentally different", calls[2]["prompt"])
        self.assertIn("plan A", calls[2]["prompt"])
        self.assertEqual(self.effort(calls[2]), "high")

    def test_first_failure_repeats_goal(self):
        ok, calls = self.go({"fail": "overloaded"}, report(status="done"))
        self.assertTrue(ok)
        self.assertIn("GOAL-X", calls[1]["prompt"])
        self.assertIn("overloaded", calls[1]["prompt"])

    def test_repeated_failure_stops(self):
        ok, calls = self.go({"fail": "usage limit"}, {"raw": "not json"}, report())
        self.assertFalse(ok)
        self.assertEqual(len(calls), 2)

    def test_timeout_is_a_failure(self):
        ok, calls = self.go({"sleep": 30}, report(status="done"), timeout=4)
        self.assertTrue(ok)
        self.assertIn("exceeded 4s", calls[1]["prompt"])

    def test_step_limit(self):
        ok, calls = self.go(report(), report(), report(), max_steps=2)
        self.assertFalse(ok)
        self.assertEqual(len(calls), 2)

    def test_question_is_answered(self):
        with mock.patch.object(agent, "ask", return_value="blue"):
            _, calls = self.go(report(status="ask_user", question="?"), report(status="done"))
        self.assertIn("The user answered: blue", calls[1]["prompt"])

    def test_new_skills_and_lessons_reach_later_prompts(self):
        self.go(report(status="done", lesson="LESSON-1"))
        (self.ws / "skills" / "x.sh").write_text("#!/bin/sh\n# SKILL-1\n")
        (self.dir / "calls").unlink()
        _, calls = self.go(report(status="done"))
        self.assertIn("LESSON-1", calls[0]["prompt"])
        self.assertIn("skills/x.sh: SKILL-1", calls[0]["prompt"])

    def test_changed_sheet_is_reviewed_once_before_finishing(self):
        flag = self.dir / "changed"
        with mock.patch.object(agent, "SHEET_CHANGED", flag), mock.patch.dict(os.environ, SHEET_ID="X"), \
                mock.patch.object(agent, "run_step", side_effect=self.touching(agent.run_step, flag)):
            ok, calls = self.go(report(status="done"), report(status="done"))
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn("design-sheet/SKILL.md: Read first", calls[0]["prompt"])
        self.assertIn("review the result as the person who will use it", calls[1]["prompt"])

    @staticmethod
    def touching(real, flag):
        def step(*a, **kw):
            flag.touch()
            return real(*a, **kw)
        return step

    def test_only_a_chatgpt_login_is_accepted(self):
        login = self.dir / "login"
        login.write_text("Logged in using ChatGPT")
        agent.ensure_subscription()
        for text in ("Logged in using an API key", "Not logged in"):
            login.write_text(text)
            with mock.patch.object(agent, "ask", return_value="n"), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                agent.ensure_subscription()


if __name__ == "__main__":
    unittest.main()
