import unittest

from tools import api_reale_moduli as a

SORGENTE = "STATO_A = 'a'\nMAX: int = 3\n_PRIVATA = 1\nminuscola = 2\n\n\ndef f(x) -> int:\n    return x\n"


class TestCostantiNelleFirme(unittest.TestCase):
    def test_costanti_pubbliche_elencate(self):
        firme = a.firme_pubbliche(SORGENTE)
        self.assertIn("costante STATO_A", firme)
        self.assertIn("costante MAX", firme)
        self.assertIn("f(x) -> int", firme)

    def test_private_e_minuscole_escluse(self):
        firme = a.firme_pubbliche(SORGENTE)
        self.assertNotIn("costante _PRIVATA", firme)
        self.assertFalse([f for f in firme if "minuscola" in f])


if __name__ == "__main__":
    unittest.main()
