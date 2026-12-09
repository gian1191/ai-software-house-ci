import sys
import unittest
from pathlib import Path
from unittest import mock

from requests.exceptions import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import sonar_main  # noqa: E402

ISSUE = {"type": "BUG", "severity": "MAJOR", "rule": "javascript:S9383",
         "component": "gian1191_ai-software-house:templates/office/a.js", "line": 7, "message": "Promessa non gestita"}
PUNTO = {"securityCategory": "weak-cryptography", "component": "gian1191_ai-software-house:tools/x.py",
         "line": 3, "message": "Controlla l'uso"}


class TestSonarMain(unittest.TestCase):
    def test_niente_segnalazioni_stringa_vuota(self):
        self.assertEqual(sonar_main.riassunto([], []), "")

    def test_una_riga_per_segnalazione(self):
        testo = sonar_main.riassunto([ISSUE], [PUNTO])
        self.assertEqual(len(testo.splitlines()), 2)
        self.assertIn("templates/office/a.js:7", testo)
        self.assertIn("PUNTO SICUREZZA", testo)

    def test_usa_il_progetto_giusto(self):
        self.assertEqual(sonar_main.PROGETTO, "gian1191_ai-software-house")


class RigaCopertura(unittest.TestCase):
    """La riga «Copertura test» che `tools/sonar_main.py` scrive (prove arrivate dal vecchio file delle prove di copertura)."""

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
