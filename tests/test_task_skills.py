"""Test per l'attivazione automatica delle skill basata su parole chiave del task."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import skills
import orchestrator


class TaskSkillsTest(unittest.TestCase):
    """Test per l'attivazione automatica delle skill basata su parole chiave del task."""

    @classmethod
    def setUpClass(cls):
        cls.ROOT = Path(__file__).parent.parent
        cls.all_skills = skills.load([cls.ROOT / "skills"])

    def setUp(self):
        # Crea un finto HouseNodes con skills e config
        self.fake = SimpleNamespace(
            skills=self.all_skills,
            config={
                "skills": {"k": 2, "max_chars": 6000, "max_distance": 1.3},
                "project": {"description": ""},
                "memory": {"enabled": False},
            },
        )
        # Patcha visual_office.emit per evitare side effects
        self.emit_patcher = mock.patch.object(orchestrator.visual_office, "emit")
        self.mock_emit = self.emit_patcher.start()

    def tearDown(self):
        self.emit_patcher.stop()

    def test_humanizer_activated_by_keywords(self):
        """Verifica che 'humanizer' si attivi per parole come 'testo', 'readme', 'copy'."""
        # La prima regola di humanizer.md
        first_rule = "Prima di consegnare ogni testo scritto per una persona"
        
        result = orchestrator.HouseNodes.skills_for(self.fake, "Developer_Agent", "Scrivi il testo e il README della pagina")
        
        self.assertIn(first_rule, result, "La skill humanizer dovrebbe essere attivata per 'testo' e 'readme'")

    def test_humanizer_not_activated_for_unrelated_task(self):
        """Verifica che 'humanizer' NON si attivi per task non correlati."""
        first_rule = "Prima di consegnare ogni testo scritto per una persona"
        
        result = orchestrator.HouseNodes.skills_for(self.fake, "Developer_Agent", "Aggiungi una funzione di somma con test")
        
        self.assertNotIn(first_rule, result, "La skill humanizer NON dovrebbe essere attivata per task di codice")


if __name__ == "__main__":
    unittest.main()
