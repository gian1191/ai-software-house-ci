import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")


class TestPaginaTraduttore(unittest.TestCase):
    def test_traduttore_caricato_prima_dell_ufficio(self):
        self.assertLess(HTML.index("/static/traduttore.js"), HTML.index("/static/office.js"))

    def test_c_e_il_pulsante_per_vedere_l_originale(self):
        self.assertIn('id="traduttore"', HTML)
        self.assertIn("Parole semplici", HTML)


if __name__ == "__main__":
    unittest.main()
