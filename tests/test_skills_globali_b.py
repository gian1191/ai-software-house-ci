"""Test per le tre skill globali condensate."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.skills import parse


class TestSkillsGlobaliCondensate(unittest.TestCase):
    SKILL_FILES = [
        "skills/impeccable-completa.md",
        "skills/redesign-progetto-esistente.md",
    ]

    def test_files_exist(self):
        for f in self.SKILL_FILES:
            self.assertTrue(Path(f).exists(), f"Manca {f}")

    def test_parse_has_name_and_description(self):
        for f in self.SKILL_FILES:
            skill = parse(Path(f))
            self.assertIsNotNone(skill, f"Parse fallito per {f}")
            self.assertTrue(skill["name"], f"name vuoto in {f}")
            self.assertTrue(skill["description"], f"description vuota in {f}")

    def test_roles_include_developer_agent(self):
        for f in self.SKILL_FILES:
            skill = parse(Path(f))
            roles_lower = [r.lower() for r in skill["roles"]]
            self.assertIn("developer_agent", roles_lower,
                          f"Developer_Agent mancante in roles di {f}: {skill['roles']}")

    def test_body_under_1800_chars(self):
        for f in self.SKILL_FILES:
            skill = parse(Path(f))
            self.assertLessEqual(len(skill["body"]), 1800,
                                 f"Corpo troppo lungo ({len(skill['body'])} char) in {f}, max 1800")

    def test_fonte_line_present(self):
        expected_sources = {
            "skills/impeccable-completa.md": "Fonte: tag git archivio/skills-sorgenti-2026-11-24, impeccable",
            "skills/redesign-progetto-esistente.md": "Fonte: tag git archivio/skills-sorgenti-2026-11-24, redesign-existing-projects",
        }
        for f, expected in expected_sources.items():
            lines = Path(f).read_text(encoding="utf-8").splitlines()
            last_non_empty = next((l.strip() for l in reversed(lines) if l.strip()), "")
            self.assertEqual(last_non_empty, expected,
                             f"Ultima riga non vuota in {f} deve essere '{expected}', trovata: '{last_non_empty}'")

    def test_max_25_lines(self):
        for f in self.SKILL_FILES:
            lines = Path(f).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), 25,
                                 f"Troppo righe ({len(lines)}) in {f}, max 25")


if __name__ == "__main__":
    unittest.main()
