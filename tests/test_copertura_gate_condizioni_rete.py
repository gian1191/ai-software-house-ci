import io
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

from tools import sonar_gate_condizioni as g


def risposta(codice=200, corpo=None):
    r = mock.Mock(status_code=codice)
    r.json.return_value = corpo or {}
    r.raise_for_status.side_effect = None if codice < 400 else requests.HTTPError("x")
    return r


def esegui(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        codice = g.main(argv)
    return codice, out.getvalue()


class TestLeggiStato(unittest.TestCase):
    def test_main_e_pr_usano_parametri_diversi(self):
        with mock.patch.object(g.requests, "get", return_value=risposta(corpo={"a": 1})) as get:
            self.assertEqual(g.leggi_stato("t"), {"a": 1})
            self.assertEqual(get.call_args.kwargs["params"]["branch"], "main")
            g.leggi_stato("t", 7)
            self.assertEqual(get.call_args.kwargs["params"]["pullRequest"], "7")

    def test_404_vuoto_e_altri_errori_si_alzano(self):
        with mock.patch.object(g.requests, "get", return_value=risposta(404)):
            self.assertEqual(g.leggi_stato("t", 7), {})
        with mock.patch.object(g.requests, "get", return_value=risposta(500)):
            with self.assertRaises(requests.HTTPError):
                g.leggi_stato("t")


class TestMain(unittest.TestCase):
    def test_uso_sbagliato(self):
        for argv in ([], ["altro"], ["pr"]):
            codice, testo = esegui(argv)
            self.assertEqual(codice, 1)
            self.assertIn("Uso:", testo)

    def test_senza_token(self):
        with mock.patch.object(g, "load_dotenv"), mock.patch.dict(g.os.environ, {}, clear=True):
            codice, testo = esegui(["main"])
        self.assertEqual(codice, 1)
        self.assertIn("SONAR_TOKEN mancante", testo)

    def test_sonar_non_raggiungibile(self):
        with mock.patch.object(g, "load_dotenv"), mock.patch.dict(g.os.environ, {"SONAR_TOKEN": "t"}), \
                mock.patch.object(g, "leggi_stato", side_effect=requests.ConnectionError("giù")):
            codice, testo = esegui(["main"])
        self.assertEqual(codice, 1)
        self.assertIn("non raggiungibile", testo)

    def test_esito_su_pr_e_su_main(self):
        with mock.patch.object(g, "load_dotenv"), mock.patch.dict(g.os.environ, {"SONAR_TOKEN": "t"}), \
                mock.patch.object(g, "leggi_stato", return_value={}), \
                mock.patch.object(g, "chiavi_ignorate", return_value=set()), \
                mock.patch.object(g, "copertura_bloccante", return_value=False):
            codice, testo = esegui(["pr", "12"])
            self.assertEqual(codice, 1)
            self.assertIn("Sonar su PR 12", testo)
            with mock.patch.object(g, "esito", return_value=(True, "ok")):
                self.assertEqual(esegui(["main"]), (0, "Sonar su main: ok\n"))

    def test_come_script_senza_argomenti(self):
        with mock.patch.object(sys, "argv", ["x"]), self.assertRaises(SystemExit) as c, redirect_stdout(io.StringIO()):
            runpy.run_module("tools.sonar_gate_condizioni", run_name="__main__")
        self.assertEqual(c.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
