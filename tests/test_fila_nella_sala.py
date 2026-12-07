import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestFilaNellaSala(unittest.TestCase):
    def test_c_e_il_pulsante_fila_della_casa_accanto_agli_altri(self):
        self.assertIn('data-filter="fila"', HTML)
        self.assertLess(HTML.index('data-filter="claude"'), HTML.index('data-filter="fila"'))

    def test_il_programma_della_fila_e_caricato(self):
        self.assertIn("fila_casa.js", PEZZI)


if __name__ == "__main__":
    unittest.main()
