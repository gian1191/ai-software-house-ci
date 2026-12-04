import unittest

from tools.workspace import _replace_once

CODICE = "def a():\n    return 1\n\n\ndef calcola_totale(prezzi):\n    return sum(prezzi)\n"


class SearchCortoTest(unittest.TestCase):
    def test_una_riga_quasi_uguale_si_applica(self):
        out = _replace_once(CODICE, "def calcola_totale(prezzi) :", "def calcola_totale(prezzi, iva=0):")
        self.assertIn("iva=0", out)

    def test_una_riga_diversa_non_si_applica(self):
        self.assertIsNone(_replace_once(CODICE, "def somma_tutto(valori):", "def x():"))

    def test_due_righe_ambigue_non_si_applicano(self):
        doppio = "x = 1\ny = 2\n\nx = 1\ny = 3\n"
        self.assertIsNone(_replace_once(doppio, "x = 1\ny = 4", "z = 0"))


if __name__ == "__main__":
    unittest.main()
