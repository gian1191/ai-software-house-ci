import unittest
from pathlib import Path

CSS_PATH = Path(__file__).resolve().parents[1] / "templates" / "office" / "office.css"

class SimulatoreOminoCssAccentoTest(unittest.TestCase):
    """Verifica che l'accento dell'iPhone sia presente e che Hacker rimanga invariato."""

    def setUp(self):
        self.css = CSS_PATH.read_text(encoding="utf-8")

    def test_accento_iphone_presente(self):
        """L'assegnazione dell'accento per la scrivania iPhone deve apparire nel foglio di stile."""
        self.assertIn("#desk-iphone { --accent: var(--iphone); }", self.css)

    def test_accento_hacker_presente(self):
        """La vecchia assegnazione per la scrivania Hacker non deve mai scomparire."""
        self.assertIn("#desk-hacker { --accent: var(--hacker); }", self.css)

if __name__ == "__main__":
    unittest.main()
