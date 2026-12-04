import unittest
from pathlib import Path

JS_FILE = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestSimulatoreOminoJSTelefono(unittest.TestCase):
    def test_iphone_presente_in_phone(self):
        self.assertIn('iphone: { home:', JS_FILE)

    def test_hacker_invariato(self):
        self.assertIn('hacker: { home: [57, 60]', JS_FILE)


if __name__ == "__main__":
    unittest.main()
