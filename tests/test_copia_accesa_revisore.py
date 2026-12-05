import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_pubblica, revisore_sonar_gate, sonar_copertura
from tools import sonar_gate_condizioni as gate

VERDE = {"projectStatus": {"status": "OK", "conditions": []}}


def gh(uscita, codice=0):
    return mock.Mock(return_value=mock.Mock(returncode=codice, stdout=uscita))


class TestRevisore(unittest.TestCase):
    def test_sceglie_la_copia_solo_se_accesa(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ):
            os.environ.pop("CONTROLLI_PUBBLICI", None)
            comando = mock.Mock(return_value=(0, "ok"))
            revisore_sonar_gate.sezione_gate_sonar("pr-5", d, comando)
            self.assertEqual(comando.call_args.args[0][-2:], ["pr", "5"])
            os.environ["CONTROLLI_PUBBLICI"] = "1"
            revisore_sonar_gate.sezione_gate_sonar("pr-5", d, comando)
            self.assertEqual(comando.call_args.args[0][-2:], ["copia", "5"])


class TestNellaCopia(unittest.TestCase):
    def leggi(self, esegui, elenco=None, errore=None):
        dati = {"pullRequests": elenco or []}
        with mock.patch.object(sonar_copertura, "_chiedi", return_value=dati, side_effect=errore), \
                mock.patch.object(gate, "leggi_stato", return_value=VERDE) as leggi:
            return gate.stato_nella_copia("t", 5, esegui), leggi

    def test_trova_la_gemella(self):
        stato, leggi = self.leggi(gh("ai-house/x\n"), [{"key": "9", "branch": "casa/x"}])
        self.assertEqual(stato, VERDE)
        leggi.assert_called_once_with("t", 9, promozione_pubblica.PROGETTO)

    def test_senza_gemella_o_senza_risposte(self):
        self.assertEqual(self.leggi(gh("ai-house/x"))[0], {})
        self.assertEqual(self.leggi(gh("", 1))[0], {})
        self.assertEqual(self.leggi(gh("altro-ramo"))[0], {})
        self.assertEqual(self.leggi(gh("ai-house/x"), errore=sonar_copertura.CoperturaNonLetta("no"))[0], {})

    def lancia(self, **stato):
        uscita = io.StringIO()
        with mock.patch.object(gate, "stato_nella_copia", **stato), contextlib.redirect_stdout(uscita):
            return gate.main(["copia", "5"]), uscita.getvalue()

    def test_da_riga_di_comando(self):
        self.assertEqual(self.lancia(return_value=VERDE)[0], 0)
        self.assertEqual(self.lancia(return_value={})[0], 1)
        codice, testo = self.lancia(side_effect=OSError("giù"))
        self.assertEqual(codice, 1)
        self.assertIn("non raggiungibile", testo)


if __name__ == "__main__":
    unittest.main()
