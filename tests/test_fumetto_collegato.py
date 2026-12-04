import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")


class TestFumettoCollegato(unittest.TestCase):
    def test_il_fumetto_viene_tenuto_dentro_la_mappa(self):
        self.assertIn('window.Fumetto.tieniDentro(bubble, $("map"))', JS)

    def test_il_programma_dei_fumetti_e_caricato_prima_di_quello_dell_ufficio(self):
        self.assertIn("/static/fumetto.js", HTML)
        self.assertLess(HTML.index("/static/fumetto.js"), HTML.index("/static/office.js"))


if __name__ == "__main__":
    unittest.main()
