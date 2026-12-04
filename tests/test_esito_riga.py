import unittest

from tools import esito_riga


class TestEsitoRiga(unittest.TestCase):
    def test_esito_vero_approvato(self):
        self.assertTrue(esito_riga.esito_valido("✅ approvato dopo 1 cicli"))

    def test_esito_vero_non_approvato(self):
        self.assertTrue(esito_riga.esito_valido("⚠️ non approvato entro i cicli massimi dopo 7 cicli"))

    def test_testo_di_prova_rifiutato(self):
        self.assertFalse(esito_riga.esito_valido("a-1: finito x ✅ approvato dopo 1 cicli (sessione 'S1')"))

    def test_riga_vuota_rifiutata(self):
        self.assertFalse(esito_riga.esito_valido(""))
        self.assertFalse(esito_riga.esito_valido(None))

    def test_ultimo_esito_salta_il_testo_strano(self):
        righe = ["✅ approvato dopo 2 cicli", "rumore", "x: finito ✅ approvato dopo 1 cicli"]
        self.assertEqual(esito_riga.ultimo_esito(righe), "✅ approvato dopo 2 cicli")

    def test_nessun_esito(self):
        self.assertEqual(esito_riga.ultimo_esito(["niente"]), "")


if __name__ == "__main__":
    unittest.main()
