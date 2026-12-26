import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "evals"), str(ROOT / "tools")]
import fixture  # noqa: E402
import review  # noqa: E402
import understanding  # noqa: E402


class EvalTest(unittest.TestCase):
    def test_guides_are_found_in_commands(self):
        text = "cat /app/skills/{clean-data,design-sheet}/SKILL.md; cat /app/skills/fix-sheet/SKILL.md; ls skills/"
        self.assertEqual(understanding.guides_in(text), {"clean-data", "design-sheet", "fix-sheet"})

    def test_cases_are_complete_and_sheets_load(self):
        data = json.loads((ROOT / "evals/understanding.json").read_text())
        guides = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
        for c in data["cases"]:
            self.assertIn(c["sheet"], data["sheets"])
            self.assertLessEqual(set(c["guide"]), guides)
        for s in data["sheets"].values():
            for rows in s["tabs"].values():
                review.audit(fixture.grid(rows))
