import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestDiagnosiPagina(unittest.TestCase):
    def test_il_programma_e_caricato_per_primo(self):
        self.assertEqual(PEZZI[0], "diagnosi.js")
        self.assertEqual(HTML.count("<script src="), 1, "un solo pacco con tutti i programmi")


if __name__ == "__main__":
    unittest.main()
