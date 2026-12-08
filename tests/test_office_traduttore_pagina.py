import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestPaginaTraduttore(unittest.TestCase):
    def test_traduttore_caricato_prima_dell_ufficio(self):
        self.assertLess(PEZZI.index("traduttore.js"), PEZZI.index("office.js"))

    def test_c_e_il_pulsante_per_vedere_l_originale(self):
        self.assertIn('id="traduttore"', HTML)
        self.assertIn("Parole semplici", HTML)


if __name__ == "__main__":
    unittest.main()
