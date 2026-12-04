import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copertura_righe_nuove as cop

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


class TestRigheNuove(unittest.TestCase):
    def test_righe_aggiunte_e_cambiate(self):
        self.assertEqual(cop.righe_nuove(DIFF), {"tools/a.py": {4, 5, 12}})

    def test_righe_solo_tolte_non_contano(self):
        self.assertNotIn("tools/b.py", cop.righe_nuove(DIFF))


class TestCalcola(unittest.TestCase):
    def test_conta_solo_righe_eseguibili(self):
        nuove = {"tools/a.py": {4, 5, 12, 99}}
        totale, coperte, scoperte = cop.calcola(nuove, cop.righe_misurate(XML))
        self.assertEqual((totale, coperte), (3, 2))
        self.assertEqual(scoperte, ["tools/a.py:5"])

    def test_file_non_misurato_si_salta(self):
        self.assertEqual(cop.calcola({"altro.py": {1}}, cop.righe_misurate(XML)), (0, 0, []))

    def test_percentuale_senza_righe_e_cento(self):
        self.assertEqual(cop.percentuale(0, 0), 100.0)
        self.assertAlmostEqual(cop.percentuale(3, 2), 66.666, places=2)


class TestMain(unittest.TestCase):
    def _lancia(self, argv):
        with tempfile.TemporaryDirectory() as cartella:
            Path(cartella, "r.xml").write_text(XML, encoding="utf-8")
            vecchia = os.getcwd()
            os.chdir(cartella)
            try:
                with mock.patch.object(cop, "diff_rispetto", return_value=DIFF):
                    return cop.main(["--rapporto", "r.xml"] + argv)
            finally:
                os.chdir(vecchia)

    def test_informativo_esce_sempre_con_zero(self):
        self.assertEqual(self._lancia([]), 0)

    def test_con_blocca_sotto_soglia_esce_con_uno(self):
        self.assertEqual(self._lancia(["--blocca"]), 1)

    def test_con_blocca_e_soglia_bassa_esce_con_zero(self):
        self.assertEqual(self._lancia(["--blocca", "--soglia", "50"]), 0)

    def test_rapporto_mancante_non_blocca(self):
        self.assertEqual(cop.main(["--rapporto", "non_esiste.xml", "--blocca"]), 0)

    def test_base_con_opzione_si_rifiuta(self):
        with self.assertRaises(ValueError):
            cop.diff_rispetto("--output=/tmp/x")

    def test_rapporto_fuori_dalla_cartella_si_rifiuta(self):
        with self.assertRaises(ValueError):
            cop.main(["--rapporto", "/etc/passwd"])


if __name__ == "__main__":
    unittest.main()
