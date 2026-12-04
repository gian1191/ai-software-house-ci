import unittest
from pathlib import Path

HTML_PATH = Path(__file__).resolve().parents[1] / "templates" / "office" / "index.html"


class TestRiconnettiPagina(unittest.TestCase):
    def setUp(self):
        self.html = HTML_PATH.read_text(encoding="utf-8")

    def test_ordine_riconnetti_tra_diagnosi_e_office(self):
        """riconnetti.js deve venire dopo diagnosi.js e prima di office.js"""
        idx_diagnosi = self.html.index('<script src="/static/diagnosi.js">')
        idx_riconnetti = self.html.index('<script src="/static/riconnetti.js">')
        idx_office = self.html.index('<script src="/static/office.js">')

        self.assertGreater(idx_riconnetti, idx_diagnosi, "riconnetti.js deve venire dopo diagnosi.js")
        self.assertLess(idx_riconnetti, idx_office, "riconnetti.js deve venire prima di office.js")

    def test_diagnosi_primo_script(self):
        """diagnosi.js deve rimanere il primo <script src= del file"""
        primo = self.html.index("<script src=")
        primo_tag = self.html[primo:].split(">", 1)[0]
        self.assertIn("/static/diagnosi.js", primo_tag)


if __name__ == "__main__":
    unittest.main()
