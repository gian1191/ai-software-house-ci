import unittest

from tools import pulizia_fila

ORDINE_CHE_TOGLIE = """FILE: a.js
<<<<<<< SEARCH
vecchio();
=======
>>>>>>> REPLACE
"""


class TestOrdineCheTogliCodice(unittest.TestCase):
    def test_e_gia_fatto_se_il_pezzo_non_c_e_piu(self):
        fatto, _ = pulizia_fila.gia_in_main(ORDINE_CHE_TOGLIE, lambda percorso: "nuovo();\n")
        self.assertTrue(fatto)

    def test_non_e_fatto_se_il_pezzo_c_e_ancora(self):
        fatto, _ = pulizia_fila.gia_in_main(ORDINE_CHE_TOGLIE, lambda percorso: "vecchio();\n")
        self.assertFalse(fatto)

    def test_non_e_fatto_se_il_file_manca(self):
        fatto, _ = pulizia_fila.gia_in_main(ORDINE_CHE_TOGLIE, lambda percorso: None)
        self.assertFalse(fatto)


if __name__ == "__main__":
    unittest.main()
