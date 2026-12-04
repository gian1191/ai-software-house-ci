import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarJsPulsante(unittest.TestCase):
    def test_errore_gestito(self):
        testo = (BASE / "templates/office/rilancia_pulsante.js").read_text(encoding="utf-8")
        self.assertIn('aggiorna().catch(() => {});', testo)


if __name__ == "__main__":
    unittest.main()
