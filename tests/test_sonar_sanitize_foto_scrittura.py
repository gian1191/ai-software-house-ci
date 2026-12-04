import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSonarSanitizeFotoScrittura(unittest.TestCase):
    def test_scrittura_esplicita(self):
        testo = (BASE / "tools" / "sanitize.py").read_text(encoding="utf-8")
        self.assertIn('with open(page, "w", encoding="utf-8") as fuori:', testo)


if __name__ == "__main__":
    unittest.main()
