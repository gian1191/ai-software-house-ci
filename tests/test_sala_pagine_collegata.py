import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")


class TestSalaPagineCollegata(unittest.TestCase):
    def test_la_sala_usa_le_pagine(self):
        self.assertIn("SalaPagine.applica(list)", JS)

    def test_la_pagina_carica_il_programma_dopo_quello_dell_ufficio(self):
        self.assertIn("/static/sala_pagine.js", HTML)
        self.assertLess(HTML.index("/static/office.js"), HTML.index("/static/sala_pagine.js"))


if __name__ == "__main__":
    unittest.main()
