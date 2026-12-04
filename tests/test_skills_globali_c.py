"""Test per le 5 skill globali condensate."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.skills import parse


class TestSkillsGlobaliC(unittest.TestCase):
    """Valida le 5 skill create in skills/."""

    SKILL_FILES = [
        "skills/design-md-stitch.md",
        "skills/brand-kit.md",
        "skills/immagine-a-codice.md",
        "skills/output-completo.md",
    ]

    def test_skills_exist_and_parse(self):
        for rel in self.SKILL_FILES:
            path = Path(rel)
            self.assertTrue(path.exists(), f"Manca {rel}")
            skill = parse(path)
            self.assertIsNotNone(skill, f"Frontmatter non valido in {rel}")
            self.assertTrue(skill["name"], f"name vuoto in {rel}")
            self.assertTrue(skill["description"], f"description vuoto in {rel}")
            self.assertIn("Developer_Agent", skill["roles"], f"roles senza Developer_Agent in {rel}")
            body_len = len(skill["body"])
            self.assertLess(body_len, 1800, f"Corpo {body_len} caratteri >= 1800 in {rel}")
            lines = skill["body"].count("\n") + 1
            self.assertLessEqual(lines, 25, f"Corpo {lines} righe > 25 in {rel}")


if __name__ == "__main__":
    unittest.main()
