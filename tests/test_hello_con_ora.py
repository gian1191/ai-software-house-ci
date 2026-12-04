import unittest
from pathlib import Path

SORGENTE = (Path(__file__).resolve().parent.parent / "tools" / "visual_office.py").read_text(encoding="utf-8")


class TestHelloConOra(unittest.TestCase):
    def test_il_primo_hello_porta_l_ora(self):
        self.assertIn("{'version': version, 'aggiornata': ora_pagina(templates)}", SORGENTE)

    def test_anche_l_hello_di_pagina_aggiornata_porta_l_ora(self):
        self.assertEqual(SORGENTE.count("'aggiornata': ora_pagina(templates)"), 2)


if __name__ == "__main__":
    unittest.main()
