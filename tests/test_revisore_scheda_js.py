import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "templates" / "office" / "revisore_scheda.js"


class TestRevisoreSchedaJs(unittest.TestCase):
    def test_il_file_c_e_legge_le_revisioni(self):
        contenuto = JS.read_text(encoding="utf-8")
        self.assertIn("/api/revisioni", contenuto)
        self.assertIn("setInterval", contenuto)
        self.assertIn("5000", contenuto)

    def test_testo_sempre_come_testo_mai_come_html(self):
        contenuto = JS.read_text(encoding="utf-8")
        self.assertIn("textContent", contenuto)
        self.assertNotIn("innerHTML", contenuto)


if __name__ == "__main__":
    unittest.main()
