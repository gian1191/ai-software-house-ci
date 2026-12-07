import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestFumettoCollegato(unittest.TestCase):
    def test_il_fumetto_viene_tenuto_dentro_la_mappa(self):
        self.assertIn('window.Fumetto.tieniDentro(bubble, $("map"))', JS)

    def test_il_programma_dei_fumetti_e_caricato_prima_di_quello_dell_ufficio(self):
        self.assertIn("fumetto.js", PEZZI)
        self.assertLess(PEZZI.index("fumetto.js"), PEZZI.index("office.js"))


if __name__ == "__main__":
    unittest.main()
