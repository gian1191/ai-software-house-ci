import unittest
from pathlib import Path

TESTO = (Path(__file__).resolve().parent.parent / "tools" / "visual_office.py").read_text(encoding="utf-8")


class TestUnaPerOrdineFlusso(unittest.TestCase):
    def test_il_flusso_calcola_l_elenco_una_volta_per_giro(self):
        self.assertEqual(TESTO.count("una_per_ordine = elenco_pagina("), 1)

    def test_stati_ed_eventi_usano_l_elenco_unico(self):
        self.assertIn('for s in una_per_ordine)', TESTO)
        self.assertIn("json.dumps(una_per_ordine,", TESTO)
        self.assertIn('[s for s in una_per_ordine if s["session"] in touched]', TESTO)


if __name__ == "__main__":
    unittest.main()
