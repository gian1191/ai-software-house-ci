import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarSanitizePrezzo(unittest.TestCase):
    def test_riga_cambiata(self):
        testo = (BASE / "tools" / "sanitize.py").read_text(encoding="utf-8")
        self.assertIn(r"\d{1,9}[.,]\d{2}", testo)
        self.assertNotIn(r"\d+[.,]\d{2}", testo)


if __name__ == "__main__":
    unittest.main()
