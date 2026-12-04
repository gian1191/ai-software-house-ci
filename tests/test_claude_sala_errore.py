"""Test di regressione: la scheda «Claude al lavoro» propaga gli errori al registro di diagnosi."""
import unittest
from pathlib import Path

CLAUDE_SALA = Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.js"


class TestClaudeSalaErrore(unittest.TestCase):
    def setUp(self):
        self.testo = CLAUDE_SALA.read_text(encoding="utf-8")

    def test_catch_con_errore_e_messaggio(self):
        """Il catch ora riceve l'errore e invia un messaggio «scheda Claude:» al registro."""
        self.assertIn("catch (errore) {", self.testo)
        self.assertIn("scheda Claude:", self.testo)

    def test_non_ci_piu_catch_silenzioso(self):
        """Il vecchio catch vuoto che inghiottiva l'errore non deve più esistere."""
        self.assertNotIn("} catch { /* l'ufficio riprova al prossimo giro */ }", self.testo)


if __name__ == "__main__":
    unittest.main()
