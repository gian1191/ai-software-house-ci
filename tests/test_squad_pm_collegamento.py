"""Test di verifica collegamento squad_pm in orchestrator.py."""

import unittest
from pathlib import Path
import inspect

import orchestrator


class TestSquadPmCollegamento(unittest.TestCase):
    """Verifica che l'integrazione squad_pm sia presente in orchestrator.py."""

    def test_defaults_squad_pm_false(self):
        """DEFAULTS['workflow']['squad_pm'] deve essere False di default."""
        self.assertFalse(orchestrator.DEFAULTS["workflow"]["squad_pm"])

    def test_orchestrator_contiene_squad_pm_scrivi_con_squadra(self):
        """orchestrator.py deve contenere la chiamata a squad_pm.scrivi_con_squadra."""
        orchestrator_path = Path(inspect.getfile(orchestrator))
        content = orchestrator_path.read_text(encoding="utf-8")
        self.assertIn("squad_pm.scrivi_con_squadra", content)

    def test_orchestrator_contiene_router_classify(self):
        """orchestrator.py deve contenere la chiamata a router.classify."""
        orchestrator_path = Path(inspect.getfile(orchestrator))
        content = orchestrator_path.read_text(encoding="utf-8")
        self.assertIn("router.classify", content)


if __name__ == "__main__":
    unittest.main()
