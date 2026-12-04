import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.css").read_text(encoding="utf-8")


class TestSimulatoreOminoCss(unittest.TestCase):
    def test_iphone_color_variable_exists(self):
        """Verifica che la variabile --iphone sia presente con il valore corretto."""
        self.assertIn("--iphone: #8fa8bf;", CSS)

    def test_hacker_color_variable_unchanged(self):
        """Verifica che la variabile --hacker rimanga invariata."""
        self.assertIn("--hacker: #ff6e6e;", CSS)


if __name__ == "__main__":
    unittest.main()
