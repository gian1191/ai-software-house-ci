import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class TestSimulatoreOminoJsRuoli(unittest.TestCase):
    def test_ruolo_iphone_presente_in_roles(self):
        testo = (BASE / "templates" / "office" / "office.js").read_text(encoding="utf-8")
        # Verifica la nuova voce iPhone
        self.assertIn('iphone: { name: "iPhone"', testo)
        self.assertIn('desk: "desk-iphone"', testo)
        # Verifica che hacker non sia stato toccato
        self.assertIn('hacker: { name: "Hacker"', testo)


if __name__ == "__main__":
    unittest.main()
