import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestRilanciaPulsantePagina(unittest.TestCase):
    def test_la_pagina_carica_il_pulsante_dopo_il_programma_dell_ufficio(self):
        self.assertIn("/static/rilancia_pulsante.js", HTML)
        self.assertLess(HTML.index("/static/office.js"), HTML.index("/static/rilancia_pulsante.js"))


if __name__ == "__main__":
    unittest.main()
