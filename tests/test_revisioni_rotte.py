import json
import unittest
from unittest import mock

from tools import revisioni_rotte


class TestRevisioniRotte(unittest.TestCase):
    def test_elenco(self):
        with mock.patch("tools.revisioni_web.lavori_in_attesa", return_value=[{"tema": "a", "riga": "r"}]):
            self.assertEqual(revisioni_rotte.elenco("/x"), (200, {"lavori": [{"tema": "a", "riga": "r"}]}))

    def test_senza_intestazione_rifiutata(self):
        codice, dati = revisioni_rotte.conferma_da_richiesta("/x", json.dumps({"tema": "a"}).encode(), None)
        self.assertEqual(codice, 400)
        self.assertFalse(dati["ok"])

    def test_corpo_rotto_rifiutato(self):
        self.assertEqual(revisioni_rotte.conferma_da_richiesta("/x", b"{", "1")[0], 400)

    def test_tema_non_in_attesa(self):
        with mock.patch("tools.revisioni_web.conferma", return_value=False):
            self.assertEqual(revisioni_rotte.conferma_da_richiesta("/x", b'{"tema": "a"}', "1")[0], 409)

    def test_conferma_riuscita(self):
        with mock.patch("tools.revisioni_web.conferma", return_value=True) as c:
            codice, dati = revisioni_rotte.conferma_da_richiesta("/x", b'{"tema": "a"}', "1")
        self.assertEqual((codice, dati["ok"]), (200, True))
        c.assert_called_once_with("/x", "a")


if __name__ == "__main__":
    unittest.main()
