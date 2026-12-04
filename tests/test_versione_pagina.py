import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")


class TestVersionePagina(unittest.TestCase):
    def test_in_alto_c_e_lo_spazio_per_la_versione(self):
        self.assertIn('id="versione"', HTML)

    def test_la_scritta_dice_versione_della_pagina(self):
        self.assertIn("Versione della pagina: ", JS)
        self.assertIn('$("versione")', JS)


if __name__ == "__main__":
    unittest.main()
