"""Test per le 6 nuove skill: verifica frontmatter e coerenza name/file."""
import unittest
from pathlib import Path
from tools import skills


class NuoveSkillsTest(unittest.TestCase):
    SKILL_FILES = [
        "prompt-craft.md",
        "report-scqa.md",
        "grill-me.md",
        "obiettivo-autonomo.md",
        "team-di-agenti.md",
        "hook-di-sicurezza.md",
    ]

    def setUp(self):
        self.skills_dir = Path(__file__).parent.parent / "skills"
        self.loaded = skills.load([self.skills_dir])

    def test_all_skill_files_exist(self):
        for fname in self.SKILL_FILES:
            path = self.skills_dir / fname
            self.assertTrue(path.exists(), f"Manca il file {fname}")

    def test_each_skill_has_required_fields(self):
        for fname in self.SKILL_FILES:
            name = fname[:-3]  # rimuove .md
            skill = self.loaded.get(name)
            self.assertIsNotNone(skill, f"Skill {name} non caricata da tools.skills.load")
            self.assertIn("name", skill)
            self.assertIn("description", skill)
            self.assertIn("roles", skill)
            self.assertTrue(skill["name"], f"name vuoto per {name}")
            self.assertTrue(skill["description"], f"description vuota per {name}")
            self.assertIsInstance(skill["roles"], list)
            self.assertTrue(len(skill["roles"]) > 0, f"roles vuoto per {name}")

    def test_name_matches_filename(self):
        for fname in self.SKILL_FILES:
            expected_name = fname[:-3]
            skill = self.loaded.get(expected_name)
            self.assertIsNotNone(skill)
            self.assertEqual(skill["name"], expected_name,
                             f"name nel frontmatter ({skill['name']}) != nome file ({expected_name})")

    def test_parse_directly(self):
        """Verifica anche parse() su ogni file singolarmente."""
        for fname in self.SKILL_FILES:
            path = self.skills_dir / fname
            parsed = skills.parse(path)
            self.assertIsNotNone(parsed, f"parse() ha restituito None per {fname}")
            self.assertEqual(parsed["name"], fname[:-3])
            self.assertTrue(parsed["description"])
            self.assertIsInstance(parsed["roles"], list)
            self.assertTrue(len(parsed["roles"]) > 0)


if __name__ == "__main__":
    unittest.main()
