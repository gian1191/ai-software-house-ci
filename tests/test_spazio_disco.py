"""Test per tools.spazio_disco - usa solo numeri finti, niente disco vero."""
import unittest
from tools import spazio_disco


class TestSpazioDisco(unittest.TestCase):
    def test_livello_spazio_ok(self):
        self.assertEqual(spazio_disco.livello_spazio(55.0, 228.0), "ok")

    def test_livello_spazio_attenzione(self):
        self.assertEqual(spazio_disco.livello_spazio(15.0, 100.0), "attenzione")

    def test_livello_spazio_critico(self):
        self.assertEqual(spazio_disco.livello_spazio(5.0, 100.0), "critico")

    def test_livello_spazio_bordi_inclusi(self):
        # Esattamente 20 GB -> ok (non < 20)
        self.assertEqual(spazio_disco.livello_spazio(20.0, 100.0), "ok")
        # Esattamente 8 GB -> attenzione (non < 8, ma < 20)
        self.assertEqual(spazio_disco.livello_spazio(8.0, 100.0), "attenzione")

    def test_livello_spazio_totale_zero_o_negativo(self):
        self.assertEqual(spazio_disco.livello_spazio(10.0, 0.0), "critico")
        self.assertEqual(spazio_disco.livello_spazio(10.0, -1.0), "critico")

    def test_riga_spazio_formato(self):
        riga = spazio_disco.riga_spazio(55.0, 228.0)
        self.assertIn("55.0 GB liberi su 228.0 GB", riga)
        self.assertIn("(ok)", riga)


if __name__ == "__main__":
    unittest.main()
