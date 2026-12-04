import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestFilaNellaSala(unittest.TestCase):
    def test_c_e_il_pulsante_fila_della_casa_accanto_agli_altri(self):
        self.assertIn('data-filter="fila"', HTML)
        self.assertLess(HTML.index('data-filter="claude"'), HTML.index('data-filter="fila"'))

    def test_il_programma_della_fila_e_caricato(self):
        self.assertIn("/static/fila_casa.js", HTML)


if __name__ == "__main__":
    unittest.main()
