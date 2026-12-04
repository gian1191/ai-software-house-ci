"""Le skill frontend della casa: file validi e nomi coerenti col nome del file."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import skills  # noqa: E402

NAMES = ["ui-brutalista-industriale", "ui-minimalista", "design-md-brand", "frontend-ordine-di-lavoro", "impeccable-completa", "taste-frontend"]


class TestSkillsFrontend(unittest.TestCase):
    def test_skill_valide(self):
        for name in NAMES:
            skill = skills.parse(ROOT / "skills" / f"{name}.md")
            self.assertIsNotNone(skill, name)
            self.assertEqual(skill["name"], name)
            self.assertIn("Developer_Agent", skill["roles"])
            self.assertTrue(skill["description"])


if __name__ == "__main__":
    unittest.main()
