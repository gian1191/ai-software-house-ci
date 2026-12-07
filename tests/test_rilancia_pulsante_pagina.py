import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestRilanciaPulsantePagina(unittest.TestCase):
    def test_la_pagina_carica_il_pulsante_dopo_il_programma_dell_ufficio(self):
        self.assertIn("rilancia_pulsante.js", PEZZI)
        self.assertLess(PEZZI.index("office.js"), PEZZI.index("rilancia_pulsante.js"))


if __name__ == "__main__":
    unittest.main()
