import os
import tempfile
import unittest
from pathlib import Path

from tools import copertura_classifica as cla

XML = """<coverage><packages><package><classes>
<class filename="tools/a.py"><lines>
<line number="1" hits="1"/><line number="2" hits="0"/><line number="3" hits="0"/>
</lines></class>
<class filename="tools/b.py"><lines><line number="1" hits="1"/><line number="2" hits="1"/></lines></class>
<class filename="tools/c.py"><lines><line number="1" hits="0"/></lines></class>
</classes></package></packages></coverage>"""


class TestClassifica(unittest.TestCase):
    def setUp(self):
        self.misure = cla.misure_per_file(XML)

    def test_conta_righe_e_coperte(self):
        self.assertEqual(self.misure["tools/a.py"], (3, 1))
        self.assertEqual(self.misure["tools/b.py"], (2, 2))

    def test_prima_il_file_con_piu_righe_scoperte(self):
        self.assertEqual([v[0] for v in cla.classifica(self.misure)], ["tools/a.py", "tools/c.py"])

    def test_i_file_coperti_del_tutto_non_compaiono(self):
        self.assertNotIn("tools/b.py", [v[0] for v in cla.classifica(self.misure)])

    def test_percentuale_totale(self):
        self.assertAlmostEqual(cla.totale_percentuale(self.misure), 50.0)

    def _in_cartella(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        vecchia = os.getcwd()
        os.chdir(cartella.name)
        self.addCleanup(os.chdir, vecchia)
        return Path(cartella.name)

    def test_main_senza_rapporto_non_fallisce(self):
        self._in_cartella()
        self.assertIsNone(cla.main(["--rapporto", "non_esiste.xml"]))

    def test_main_con_rapporto(self):
        (self._in_cartella() / "r.xml").write_text(XML, encoding="utf-8")
        self.assertIsNone(cla.main(["--rapporto", "r.xml", "--quanti", "1"]))

    def test_rapporto_fuori_dalla_cartella_si_rifiuta(self):
        with self.assertRaises(ValueError):
            cla.main(["--rapporto", "/etc/passwd"])


if __name__ == "__main__":
    unittest.main()
