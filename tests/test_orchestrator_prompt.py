import unittest
from pathlib import Path
import tempfile
import shutil
import sys

# Aggiungi la radice del progetto al path per importare orchestrator
sys.path.insert(0, str(Path(__file__).parent.parent))

from orchestrator import load_config, HouseNodes


class TestOrchestratorPrompt(unittest.TestCase):
    """Test che verifica il prompt del Developer_Agent."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "house-config.json").write_text("{}")
        self.config = load_config(self.tmp)
        self.nodes = HouseNodes(self.config)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_developer_prompt_contains_italian_instruction(self):
        """Verifica che il prompt del Developer contenga l'istruzione di scrivere in italiano."""
        dev_prompt = self.nodes.prompts["Developer_Agent"]
        self.assertIn("Scrivi sempre e solo in italiano", dev_prompt)
        self.assertIn("anche la spiegazione: niente ragionamenti in inglese", dev_prompt)

    def test_developer_prompt_contains_original_instruction(self):
        """Verifica che il prompt del Developer contenga ancora l'istruzione originale."""
        dev_prompt = self.nodes.prompts["Developer_Agent"]
        self.assertIn("Implementi il task usando il codice che ti viene mostrato", dev_prompt)

    def test_developer_prompt_structure(self):
        """Verifica la struttura generale del prompt del Developer."""
        dev_prompt = self.nodes.prompts["Developer_Agent"]
        # Il prompt deve iniziare con il ruolo
        self.assertTrue(dev_prompt.startswith("Sei lo sviluppatore senior."))
        # Deve contenere le istruzioni principali
        self.assertIn("senza inventare righe che non vedi", dev_prompt)
        self.assertIn("Scrivi prima una spiegazione breve", dev_prompt)
        self.assertIn("FILE: percorso/relativo/alla/radice", dev_prompt)

    def test_product_manager_prompt_contains_italian_instruction(self):
        """Verifica che il prompt del Product Manager includa l'istruzione per scrivere in italiano."""
        pm_prompt = self.nodes.prompts["Product_Manager"]
        self.assertIn("Scrivi sempre e solo in italiano", pm_prompt)

    def test_product_manager_prompt_structure(self):
        """Verifica la struttura generale del prompt del Product Manager."""
        pm_prompt = self.nodes.prompts["Product_Manager"]
        # Il prompt deve contenere istruzioni chiave del PM
        self.assertIn("task di sviluppo", pm_prompt)
        self.assertIn("criteri di accettazione", pm_prompt)

if __name__ == "__main__":
    unittest.main()
