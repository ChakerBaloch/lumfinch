import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import agent  # noqa: E402
import models  # noqa: E402


class ModelsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        p = mock.patch.object(models, "AUTH", self.dir)
        p.start()
        self.addCleanup(p.stop)

    def quiet(self, f, *a, **kw):
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out):
            return f(*a, **kw)

    def test_people_can_name_an_ai_in_many_ways(self):
        for text, key in {"2": "claude", "Claude": "claude", "GPT": "chatgpt", "google": "gemini", "opus": "opus",
                          "mistralai/mistral-5-flash": "mistralai/mistral-5-flash"}.items():
            self.assertEqual(models.find(text).key, key)
        for text in ("0", "9", "banana", ""):
            self.assertIsNone(models.find(text))

    def test_only_real_switch_requests_switch(self):
        for text, want in {"/model": "", "/model gemini": "gemini", "Switch to Claude please": "Claude", "change the model": "",
                           "can you switch to chatgpt?": "chatgpt"}.items():
            self.assertEqual(models.switch_request(text), want, text)
        for text in ("change the title to Claude", "switch to blue", "change 2", "what is claude", "switch rows 1 and 2",
                     "change google to Alphabet"):
            self.assertIsNone(models.switch_request(text), text)

    def test_menu_changes_nothing_unless_signed_in(self):
        with mock.patch.object(models, "signed_in", return_value=False):
            for answers in ([""], [None], ["2", "no"], ["77"]):
                self.assertIsNone(self.quiet(models.choose, mock.Mock(side_effect=answers)))
        with mock.patch.object(models, "signed_in", return_value=True):
            self.assertEqual(self.quiet(models.choose, lambda _: "3").key, "gemini")

    def test_an_api_key_is_not_a_chatgpt_plan(self):
        for text, ok in {"Logged in using ChatGPT": True, "Logged in using an API key": False}.items():
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout=text, stderr="")):
                self.assertEqual(models.signed_in(models.CHOICES[0]), ok)

    def test_openrouter_sign_in_keeps_the_key_private(self):
        def reply(request, timeout):
            sent = json.loads(request.data)
            self.assertEqual(sent["code"], "CODE")
            self.assertNotIn(sent["code_verifier"], self.out.getvalue())
            return io.BytesIO(b'{"key": "sk-or-SECRET"}')
        with mock.patch("urllib.request.urlopen", reply):
            self.assertTrue(self.quiet(models.sign_in, models.find("gemini"), mock.Mock(side_effect=["yes", "CODE"])))
        self.assertNotIn("SECRET", self.out.getvalue())
        self.assertEqual(models.key_file().stat().st_mode & 0o777, 0o600)
        cmd, _ = models.command(models.find("gemini"), agent.SCHEMA, "o", None, "low")
        self.assertNotIn("SECRET", " ".join(cmd))

    def test_first_use_asks_which_ai(self):
        with mock.patch.object(models, "signed_in", side_effect=lambda c: c.key == "claude"), \
                mock.patch.object(agent, "ask", return_value="2"):
            self.assertEqual(self.quiet(agent.pick_model, self.dir).key, "claude")
            self.assertEqual(models.saved(self.dir).key, "claude")
        with mock.patch.object(models, "signed_in", return_value=False), mock.patch.object(agent, "ask", return_value=None), \
                self.assertRaises(SystemExit):
            self.quiet(agent.pick_model, self.dir)
        self.assertIsNone(models.saved(self.dir / "nowhere"))

    def test_a_picture_is_the_only_file_claude_may_open(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".json") as f:
            Path(f.name).write_text("{}")
            claude = models.find("claude")
            cmd, _ = models.plan_command(claude, Path(f.name), "/tmp/out", "/tmp/i.md", True, "/tmp/look/p.png")
            self.assertEqual(cmd[cmd.index("--allowedTools") + 1], f"Read(/{Path('/tmp/look/p.png').resolve()})")
            self.assertEqual(cmd[cmd.index("--tools") + 1], "Read")
            cmd, _ = models.plan_command(claude, Path(f.name), "/tmp/out", "/tmp/i.md")
            self.assertEqual(cmd[cmd.index("--tools") + 1], "")
            self.assertNotIn("--allowedTools", cmd)

    def test_claude_events(self):
        used = {"type": "tool_use", "name": "Bash", "input": {"command": "sheet info"}}
        self.assertEqual(models.read_event({"type": "assistant", "message": {"content": [used]}})["commands"], ["sheet info"])
        self.assertIn("limit", models.read_event({"type": "result", "is_error": True, "result": "limit reached"})["error"])


if __name__ == "__main__":
    unittest.main()
