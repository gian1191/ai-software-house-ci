import re
import unittest
from pathlib import Path

HTML_PATH = Path(__file__).resolve().parents[1] / "templates" / "office" / "index.html"


class TestRiconnettiPagina(unittest.TestCase):
    def setUp(self):
        self.html = HTML_PATH.read_text(encoding="utf-8")

    def pezzi(self):
        """I programmi del pacco unico (U02), nell'ordine in cui partono."""
        return re.search(r'/static/tutto\.js\?p=([^"]+)"', self.html).group(1).split(",")

    def test_ordine_riconnetti_tra_diagnosi_e_office(self):
        """riconnetti.js deve venire dopo diagnosi.js e prima di office.js"""
        pezzi = self.pezzi()
        self.assertGreater(pezzi.index("riconnetti.js"), pezzi.index("diagnosi.js"), "riconnetti.js deve venire dopo diagnosi.js")
        self.assertLess(pezzi.index("riconnetti.js"), pezzi.index("office.js"), "riconnetti.js deve venire prima di office.js")

    def test_diagnosi_primo_script(self):
        """diagnosi.js deve rimanere il primo programma che parte"""
        self.assertEqual(self.pezzi()[0], "diagnosi.js")

if __name__ == "__main__":
    unittest.main()
