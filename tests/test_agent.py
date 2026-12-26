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
            "understanding": "", "next_step": "n", "next_effort": "low", "lesson": "", "corrected": False, "learned": [], "question": "", **kw}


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
        ok, calls = self.go({"fail": "server error"}, {"raw": "not json"}, report())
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

    def finish_with(self, problems, *steps):
        """A run that changed page P, on which the program finds these problems."""
        flag = self.dir / "changed"
        self.scopes = []

        def touching(real):
            def step(*a, **kw):
                self.scopes.append(os.environ.get("SHEET_REVIEW"))
                flag.write_text('{"pages": ["P"]}\n')
                return real(*a, **kw)
            return step
        grid = mock.Mock()
        with mock.patch.object(agent, "SHEET_CHANGED", flag), mock.patch.dict(os.environ, SHEET_ID="X"), \
                mock.patch.object(agent.Session, "desk", return_value=grid), mock.patch("review.audit", return_value=problems), \
                mock.patch.object(agent.Session, "page_state", return_value="STATE-OF-PAGE"), \
                mock.patch.object(agent, "run_step", side_effect=touching(agent.run_step)):
            return self.go(*steps)

    def test_no_review_when_the_program_finds_nothing(self):
        ok, calls = self.finish_with([{"level": "consider", "where": "A", "problem": "taste"}], report(status="done"))
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)
        self.assertIn("understand-request/SKILL.md: Read first", calls[0]["prompt"])
        self.assertIn("STATE-OF-PAGE", calls[0]["prompt"])

    def test_problems_are_reviewed_once_and_only_on_those_pages(self):
        ok, calls = self.finish_with([{"level": "fix", "where": "B2", "problem": "cut off"}], report(status="done"), report(status="done"))
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn("P, B2: cut off", calls[1]["prompt"])
        self.assertIn("nothing else", calls[1]["prompt"])
        self.assertEqual(self.scopes, [None, '["P"]'])
        self.assertNotIn("SHEET_REVIEW", os.environ)

    def talk(self, inputs, steps, **kw):
        (self.dir / "steps").write_text(json.dumps(steps))
        (self.dir / "calls").unlink(missing_ok=True)
        with mock.patch.object(agent, "ask", side_effect=inputs), \
                contextlib.redirect_stdout(io.StringIO()):
            agent.chat(self.ws, **kw)
        return [json.loads(x) for x in (self.dir / "calls").read_text().splitlines()]

    def test_a_chat_is_one_conversation_and_can_resume(self):
        (self.ws / "context.md").write_text("CONTEXT-1")
        done = report(status="done")
        calls = self.talk(["hello", "", "again", "/new", "fresh", "/quit"], [done] * 3)
        self.assertEqual(["resume" in c["args"] for c in calls], [False, True, False])
        self.assertEqual(["CONTEXT-1" in c["prompt"] for c in calls], [True, False, True])
        self.assertNotIn("User: hello", calls[2]["prompt"])
        first, second = calls[0]["prompt"], calls[2]["prompt"]
        same = len(os.path.commonprefix([first, second]))
        self.assertGreater(same, len(agent.RULES) + 200)        # what never changes comes first, so that it is cached
        calls = self.talk(["back", None], [done], resume=True)
        self.assertIn("User: fresh", calls[0]["prompt"])
        with mock.patch.object(agent, "MAX_JOBS", 1):       # a long conversation starts over with a summary
            calls = self.talk(["one", "two", "/quit"], [done] * 2)
        self.assertNotIn("resume", calls[1]["args"])
        self.assertIn("User: one", calls[1]["prompt"])
        (self.ws / ".agent/chat.json").write_text('{"thread": "T1", "model": "chatgpt"}')     # left by an older version
        self.assertIn("T1", self.talk(["back", None], [done], resume=True)[0]["args"])

    def test_commands_name_their_guide(self):
        text = agent.expand("/fix the total is off")
        self.assertIn("fix-sheet/SKILL.md", text)
        self.assertIn("Their words: the total is off", text)
        self.assertEqual(agent.expand("no command"), "no command")
        self.assertIsNone(agent.expand("/nope x"))
        calls = self.talk(["/nope", "/help", "/ask how many?", "/quit"], [report(status="done")])
        self.assertEqual(len(calls), 1)
        self.assertIn("answer-question/SKILL.md", calls[0]["prompt"])

    def test_learning_reaches_the_next_run_and_can_be_undone(self):
        learned = {"action": "learn", "id": 0, "topic": "columns", "rule": "Few columns.", "words": "max four columns",
                   "scope": "always", "sure": True}
        self.talk(["max four columns please", "no, wrong list", "/quit"],
                  [report(status="done", understanding="A list", learned=[learned]), report(status="done", corrected=True)])
        self.assertNotIn("max four", (self.ws / ".agent/journal.jsonl").read_text())
        calls = self.talk(["next job", "/forget 1", "same chat", "/new", "again", "/quit"], [report(status="done")] * 3)
        self.assertIn("stop following it: Few columns.", calls[1]["prompt"])
        self.assertIn("Few columns.", calls[0]["prompt"])
        self.assertNotIn("Few columns.", calls[2]["prompt"])
        self.assertEqual(agent.open_learning(self.ws).misreads(),
                         [{"asked": "max four columns please", "understood": "A list", "said": "no, wrong list"}])

    def test_every_guide_is_well_formed(self):
        for g in agent.guides():
            self.assertEqual(g["name"], g["path"].parent.name)
            self.assertTrue(20 < len(g["description"]) <= 1024, g["name"])
            self.assertEqual("command" in g, "example" in g)

    def test_ctrl_c_returns_to_the_chat(self):
        real, hits = agent.run_step, []

        def interrupted_once(*a):
            hits.append(1)
            if len(hits) == 1:
                raise KeyboardInterrupt
            return real(*a)
        with mock.patch.object(agent, "run_step", interrupted_once):
            calls = self.talk(["one", "two", "/quit"], [report(status="done")])
        self.assertEqual(len(calls), 1)
        self.assertIn("two", calls[0]["prompt"])

    def test_switching_keeps_the_conversation(self):
        (self.dir / "login").write_text("Logged in using ChatGPT")
        claude = self.dir / "claude"
        claude.write_text(FAKE_CLAUDE)
        claude.chmod(0o755)
        calls = self.talk(["sort my guests", "switch to claude", "now by age", "and again", "/model 1", "back", "/quit"],
                          [report(status="done", summary="Sorted.")] * 4)
        self.assertEqual([c["args"][0] for c in calls], ["exec", "-p", "-p", "exec"])
        self.assertIn("User: sort my guests\nAssistant: Sorted.", calls[1]["prompt"])
        self.assertNotIn("--resume", calls[1]["args"])
        self.assertIn("--resume", calls[2]["args"])
        self.assertIn("now by age", calls[3]["prompt"])
        self.assertNotIn("resume", calls[3]["args"])
        self.assertEqual(agent.models.saved(self.ws).key, "chatgpt")

    def test_used_up_plan_offers_another_ai_and_carries_on(self):
        with mock.patch.object(agent.models, "signed_in", return_value=True):
            calls = self.talk(["sort my guests", "gpt-6-sol", "/quit"],
                              [{"fail": "You\u2019ve hit your usage limit. Upgrade"}, report(status="done")])
            self.assertEqual(len(calls), 2)      # no useless second try
            self.assertIn("sort my guests", calls[1]["prompt"])
            self.assertIn("gpt-6-sol", calls[1]["args"])
            self.assertEqual(len(self.talk(["hello", "", "/quit"], [{"fail": "usage limit"}])), 1)

    def test_forgotten_wishes_are_not_told_to_the_next_ai(self):
        (self.dir / "login").write_text("Logged in using ChatGPT")
        self.assertNotIn("tulip", self.talk(["i like tulip pink", "/forget everything", "/model gpt-6-sol", "hi", "/quit"],
                                            [report(status="done")] * 2)[1]["prompt"])


FAKE_CLAUDE = FAKE.replace('if a[:2] == ["login", "status"]:', """if a[:2] == ["auth", "status"]:
    print('{"loggedIn": true}'); sys.exit()
if a[:2] == ["login", "status"]:""").replace('print(json.dumps({"type": "thread.started", "thread_id": "T1"}))',
    'print(json.dumps({"type": "system", "subtype": "init", "session_id": "C1"}))').replace(
    'open(a[a.index("-o") + 1], "w").write(s.get("raw") or json.dumps(s))',
    'print(json.dumps({"type": "result", "is_error": False, "structured_output": s}))')


if __name__ == "__main__":
    unittest.main()
