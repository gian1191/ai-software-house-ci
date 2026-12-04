import unittest
from unittest import mock

from tools import sblocca_rotte


class TestSbloccaRotte(unittest.TestCase):
    def test_stato(self):
        with mock.patch("tools.sblocca_attese.ultimo_esito", return_value="riga"):
            self.assertEqual(sblocca_rotte.stato("/x"), (200, {"ultimo": "riga"}))

    def test_forza_senza_intestazione_rifiutata(self):
        self.assertEqual(sblocca_rotte.forza_da_richiesta("/x", None)[0], 400)
        self.assertEqual(sblocca_rotte.forza_da_richiesta("/x", "0")[0], 400)

    def test_forza_con_intestazione(self):
        with mock.patch("tools.sblocca_attese.chiedi_sblocco", return_value="ok") as c:
            codice, dati = sblocca_rotte.forza_da_richiesta("/x", "1")
        self.assertEqual((codice, dati["ok"]), (200, True))
        c.assert_called_once_with("/x")


if __name__ == "__main__":
    unittest.main()
