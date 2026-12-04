"""Prove delle letture di Sonar con risposte finte (nessuna rete)."""
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

from tools import sonar_gate_main as gate
from tools import sonar_main as sm


class Risposta:
    def __init__(self, dati, errore=None):
        self.dati, self.errore = dati, errore

    def raise_for_status(self):
        if self.errore:
            raise self.errore

    def json(self):
        return self.dati


class SonarGateMainTest(unittest.TestCase):
    def test_leggi_main_raccoglie_tre_numeri(self):
        risposte = [Risposta({"projectStatus": {"status": "OK"}}), Risposta({"total": 2}), Risposta({"total": 1})]
        with mock.patch.object(gate.requests, "get", side_effect=risposte) as get:
            self.assertEqual(gate.leggi_main("tok"), ("OK", 2, 1))
        self.assertEqual(get.call_count, 3)

    def test_leggi_main_senza_stato_e_errore(self):
        risposte = [Risposta({}), Risposta({}), Risposta({})]
        with mock.patch.object(gate.requests, "get", side_effect=risposte):
            self.assertEqual(gate.leggi_main("tok"), ("ERROR", 0, 0))

    def run_main(self, token, esito=None):
        buf = io.StringIO()
        with mock.patch.object(gate, "load_dotenv"), mock.patch.object(gate.os, "getenv", return_value=token), \
                mock.patch.object(gate, "leggi_main", return_value=esito), redirect_stdout(buf):
            return gate.main([]), buf.getvalue()

    def test_main_senza_token(self):
        codice, testo = self.run_main(None)
        self.assertEqual(codice, 1)
        self.assertIn("SONAR_TOKEN mancante", testo)

    def test_main_blocca_o_passa(self):
        codice, testo = self.run_main("t", ("ERROR", 0, 0))
        self.assertEqual(codice, 1)
        self.assertIn("SONAR BLOCCA", testo)
        codice, testo = self.run_main("t", ("OK", 0, 0))
        self.assertEqual(codice, 0)
        self.assertIn("pulito", testo)


class SonarMainTest(unittest.TestCase):
    def test_get_passa_parametri_e_solleva_errori(self):
        with mock.patch.object(sm.requests, "get", return_value=Risposta({"a": 1})) as get:
            self.assertEqual(sm._get("x", "tok", p=1), {"a": 1})
        self.assertEqual(get.call_args.kwargs["params"], {"p": 1})
        with mock.patch.object(sm.requests, "get", return_value=Risposta({}, requests.HTTPError("500"))):
            with self.assertRaises(requests.HTTPError):
                sm._get("x", "tok")

    def test_riga_copertura(self):
        with mock.patch.object(sm, "_get", return_value={"component": {"measures": [{"value": "81.6"}]}}):
            self.assertEqual(sm.riga_copertura("t"), "Copertura test: 81.6%.")
        with mock.patch.object(sm, "_get", return_value={"component": {"measures": []}}):
            self.assertIn("non misurata", sm.riga_copertura("t"))
        with mock.patch.object(sm, "_get", side_effect=requests.ConnectionError()):
            self.assertIn("non letta", sm.riga_copertura("t"))

    def test_analizzato(self):
        with mock.patch.object(sm, "_get", return_value={"analyses": [{"revision": "abc"}]}):
            self.assertTrue(sm.analizzato("t", "abc"))
            self.assertFalse(sm.analizzato("t", "zzz"))

    def run_main(self, token, argv, dati):
        buf = io.StringIO()
        with mock.patch.object(sm, "load_dotenv"), mock.patch.object(sm.os, "getenv", return_value=token), \
                mock.patch.object(sm.sys, "argv", ["x", *argv]), mock.patch.object(sm, "_get", side_effect=dati), \
                mock.patch.object(sm, "riga_copertura", return_value="Copertura test: 80%."), \
                mock.patch.object(sm.time, "sleep"), redirect_stdout(buf):
            return sm.main(), buf.getvalue()

    def test_main_senza_token(self):
        codice, testo = self.run_main(None, [], [])
        self.assertEqual(codice, 1)
        self.assertIn("SONAR_TOKEN mancante", testo)

    def test_main_pulito(self):
        codice, testo = self.run_main("t", [], [{"issues": []}, {"hotspots": []}])
        self.assertEqual(codice, 0)
        self.assertIn("nessuna segnalazione", testo)

    def test_main_con_segnalazioni_e_attesa_del_commit(self):
        issue = {"type": "BUG", "severity": "MAJOR", "rule": "r", "component": "p:a.py", "line": 1, "message": "m"}
        dati = [{"analyses": []}, {"analyses": [{"revision": "abc"}]}, {"issues": [issue]}, {"hotspots": []}]
        with mock.patch.object(sm.time, "time", side_effect=[0, 1, 2, 3, 4, 5]):
            codice, testo = self.run_main("t", ["abc"], dati)
        self.assertEqual(codice, 1)
        self.assertIn("1 cose da correggere", testo)


if __name__ == "__main__":
    unittest.main()
