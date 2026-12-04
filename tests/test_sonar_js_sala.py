import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarJsSala(unittest.TestCase):
    def test_errore_gestito(self):
        testo = (BASE / "templates/office/claude_sala.js").read_text(encoding="utf-8")
        self.assertIn('carica().catch(() => {});', testo)


if __name__ == "__main__":
    unittest.main()
