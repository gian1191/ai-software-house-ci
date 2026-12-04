import re
import unittest
from pathlib import Path


class TestRicercatoreSkill(unittest.TestCase):
    """Verifica che il Ricercatore riceva le skill in orchestrator.py."""

    def setUp(self):
        self.orchestrator_path = Path(__file__).parent.parent / "orchestrator.py"
        self.content = self.orchestrator_path.read_text(encoding="utf-8")

    def test_skills_for_researcher_present(self):
        """Verifica che self.skills_for(RESEARCHER compaia nel metodo researcher."""
        # Trova il metodo researcher
        researcher_match = re.search(
            r'def researcher\(self, state: HouseState\):.*?(?=\n    def \w+\(self, state: HouseState\):|\nclass |\n\ndef |\Z)',
            self.content,
            re.DOTALL
        )
        self.assertIsNotNone(researcher_match, "Metodo researcher non trovato in orchestrator.py")
        
        researcher_code = researcher_match.group(0)
        self.assertRegex(
            researcher_code,
            r'self\.skills_for\(RESEARCHER',
            "self.skills_for(RESEARCHER non trovato nel metodo researcher"
        )

    def test_with_skills_researcher_present(self):
        """Verifica che self.with_skills(messages, guide) compaia nel metodo researcher."""
        researcher_match = re.search(
            r'def researcher\(self, state: HouseState\):.*?(?=\n    def \w+\(self, state: HouseState\):|\nclass |\n\ndef |\Z)',
            self.content,
            re.DOTALL
        )
        self.assertIsNotNone(researcher_match, "Metodo researcher non trovato in orchestrator.py")
        
        researcher_code = researcher_match.group(0)
        self.assertRegex(
            researcher_code,
            r'self\.with_skills\(messages, guide\)',
            "self.with_skills(messages, guide) non trovato nel metodo researcher"
        )


if __name__ == "__main__":
    unittest.main()
