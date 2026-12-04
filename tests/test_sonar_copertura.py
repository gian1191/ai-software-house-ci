import unittest
from unittest import mock

from requests.exceptions import HTTPError

from tools import sonar_main


class RigaCopertura(unittest.TestCase):
    def test_senza_misura_lo_dice(self):
        with mock.patch.object(sonar_main, "_get", return_value={"component": {"measures": []}}):
            self.assertIn("non misurata", sonar_main.riga_copertura("t"))

    def test_con_misura_mostra_la_percentuale(self):
        dati = {"component": {"measures": [{"metric": "coverage", "value": "71.5"}]}}
        with mock.patch.object(sonar_main, "_get", return_value=dati):
            self.assertEqual("Copertura test: 71.5%.", sonar_main.riga_copertura("t"))

    def test_errore_di_rete_non_fa_cadere(self):
        with mock.patch.object(sonar_main, "_get", side_effect=HTTPError("404")):
            self.assertIn("non letta", sonar_main.riga_copertura("t"))


if __name__ == "__main__":
    unittest.main()
