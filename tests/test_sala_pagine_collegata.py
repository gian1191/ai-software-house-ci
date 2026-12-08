import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
JS = (OFFICE / "office.js").read_text(encoding="utf-8")
HTML = (OFFICE / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestSalaPagineCollegata(unittest.TestCase):
    def test_la_sala_usa_le_pagine(self):
        self.assertIn("SalaPagine.applica(list)", JS)

    def test_la_pagina_carica_il_programma_dopo_quello_dell_ufficio(self):
        self.assertIn("sala_pagine.js", PEZZI)
        self.assertLess(PEZZI.index("office.js"), PEZZI.index("sala_pagine.js"))


if __name__ == "__main__":
    unittest.main()
