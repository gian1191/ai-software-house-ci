import unittest

from tools import nota_errore


class TestNotaErrore(unittest.TestCase):
    def test_senza_nota_nessuna_riga(self):
        self.assertEqual(nota_errore.riga_nota({}), "")
        self.assertEqual(nota_errore.riga_nota(None), "")
        self.assertEqual(nota_errore.riga_nota({"HOUSE_NOTA_ERRORE": "   "}), "")

    def test_con_nota_riga_di_attenzione(self):
        riga = nota_errore.riga_nota({"HOUSE_NOTA_ERRORE": "test rotti"})
        self.assertIn("ATTENZIONE, il tentativo precedente è andato storto: test rotti", riga)

    def test_nota_lunga_tagliata(self):
        riga = nota_errore.riga_nota({"HOUSE_NOTA_ERRORE": "a" * 1000})
        self.assertLess(len(riga), 500)


if __name__ == "__main__":
    unittest.main()
