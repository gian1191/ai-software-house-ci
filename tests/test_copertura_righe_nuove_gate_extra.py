"""Prove aggiuntive per le righe nuove del gate e per il blocco notte.

Complementa tests/test_copertura_righe_nuove.py,
tests/test_copertura_blocco_notte_gate.py e
tests/test_copertura_gate_condizioni_rete.py senza modificare quei file.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copertura_righe_nuove as cop
from tools import sonar_blocco_notte as bn
from tools import sonar_gate_condizioni as g

DIFF = """diff --git a/tools/a.py b/tools/a.py
--- a/tools/a.py
+++ b/tools/a.py
@@ -3,0 +4,2 @@ def f():
+x = 1
+y = 2
@@ -10 +12 @@ def g():
-z = 1
+z = 2
diff --git a/tools/b.py b/tools/b.py
--- a/tools/b.py
+++ b/tools/b.py
@@ -5,2 +5,0 @@ def h():
-vecchia
-altra
"""

XML = """<coverage><packages><package><classes>
<class filename="tools/a.py"><lines>
<line number="4" hits="1"/><line number="5" hits="0"/><line number="12" hits="3"/>
</lines></class>
<class filename="tools/b.py"><lines><line number="1" hits="0"/></lines></class>
</classes></package></packages></coverage>"""


class TestRigheNuoveExtra(unittest.TestCase):
    def test_righe_nuove_da_diff_nota(self):
        self.assertEqual(cop.righe_nuove(DIFF), {"tools/a.py": {4, 5, 12}})

    def test_file_con_solo_righe_tolte_non_compare(self):
        self.assertNotIn("tools/b.py", cop.righe_nuove(DIFF))

    def test_misurate_legge_il_rapporto(self):
        misurate = cop.righe_misurate(XML)
        self.assertEqual(misurate["tools/a.py"], {4: 1, 5: 0, 12: 3})

    def test_calcola_conta_solo_le_righe_eseguibili(self):
        totale, coperte, scoperte = cop.calcola({"tools/a.py": {4, 5, 12, 99}}, cop.righe_misurate(XML))
        self.assertEqual((totale, coperte), (3, 2))
        self.assertEqual(scoperte, ["tools/a.py:5"])

    def test_percentuale_senza_righe(self):
        self.assertEqual(cop.percentuale(0, 0), 100.0)

    def test_soglia_alta_blocca(self):
        with tempfile.TemporaryDirectory() as cartella:
            Path(cartella, "r.xml").write_text(XML, encoding="utf-8")
            vecchia = os.getcwd()
            os.chdir(cartella)
            try:
                with mock.patch.object(cop, "diff_rispetto", return_value=DIFF):
                    self.assertEqual(cop.main(["--rapporto", "r.xml", "--blocca", "--soglia", "100"]), 1)
            finally:
                os.chdir(vecchia)


class TestBloccoNotteExtra(unittest.TestCase):
    def test_blocco_presente_con_gate_verde_si_toglie(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            blocco = Path(d) / "runs" / "sonar-blocco.txt"
            blocco.write_text("x")
            with mock.patch.object(bn, "leggi_gate", return_value=True):
                self.assertEqual(bn.esegui(d), "togli")
            self.assertFalse(blocco.exists())

    def test_blocco_assente_non_scrive_log(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            with mock.patch.object(bn, "leggi_gate", return_value=True):
                bn.esegui(d)
            self.assertFalse((Path(d) / "runs" / "sonar-blocco-notte.log").exists())


class TestGateCondizioniExtra(unittest.TestCase):
    def test_404_restituisce_dizionario_vuoto(self):
        r = mock.Mock(status_code=404)
        r.json.return_value = {}
        r.raise_for_status.side_effect = None
        with mock.patch.object(g.requests, "get", return_value=r):
            self.assertEqual(g.leggi_stato("t", 7), {})

    def test_errore_http_si_alza(self):
        import requests
        r = mock.Mock(status_code=500)
        r.json.return_value = {}
        r.raise_for_status.side_effect = requests.HTTPError("x")
        with mock.patch.object(g.requests, "get", return_value=r):
            with self.assertRaises(requests.HTTPError):
                g.leggi_stato("t")


if __name__ == "__main__":
    unittest.main()
