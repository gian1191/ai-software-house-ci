import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarJsScheda(unittest.TestCase):
    def test_errore_gestito(self):
        testo = (BASE / "templates/office/rilancia_scheda.js").read_text(encoding="utf-8")
        self.assertIn('rilancia(evento, bottone, sessione).catch(() => {});', testo)


if __name__ == "__main__":
    unittest.main()
