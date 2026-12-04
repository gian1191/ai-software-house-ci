import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import sonar_blocco_notte as bn


class TestLeggiGate(unittest.TestCase):
    def test_senza_token_none(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch("dotenv.load_dotenv"):
            self.assertIsNone(bn.leggi_gate())

    def test_gate_verde_e_rosso(self):
        from tools import sonar_gate_main as g
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"}), mock.patch("dotenv.load_dotenv"), \
                mock.patch.object(g, "leggi_main", return_value=("OK", 0, 0)), \
                mock.patch.object(g, "motivo_blocco", return_value=None):
            self.assertTrue(bn.leggi_gate())
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"}), mock.patch("dotenv.load_dotenv"), \
                mock.patch.object(g, "leggi_main", return_value=("ERROR", 0, 0)), \
                mock.patch.object(g, "motivo_blocco", return_value="rosso"):
            self.assertFalse(bn.leggi_gate())

    def test_errore_di_rete_none(self):
        from tools import sonar_gate_main as g
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "t"}), mock.patch("dotenv.load_dotenv"), \
                mock.patch.object(g, "leggi_main", side_effect=OSError("rete")):
            self.assertIsNone(bn.leggi_gate())


class TestEsegui(unittest.TestCase):
    def test_legge_il_gate_se_non_dato_e_toglie_il_blocco(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            blocco = Path(d) / "runs" / "sonar-blocco.txt"
            blocco.write_text("x")
            with mock.patch.object(bn, "leggi_gate", return_value=True):
                self.assertEqual(bn.esegui(d), "togli")
            self.assertFalse(blocco.exists())
            self.assertIn("togli", (Path(d) / "runs" / "sonar-blocco-notte.log").read_text())

    def test_blocco_vecchio_senza_risposta_si_toglie(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            blocco = Path(d) / "runs" / "sonar-blocco.txt"
            blocco.write_text("x")
            vecchio = time.time() - 7 * 3600
            os.utime(blocco, (vecchio, vecchio))
            with mock.patch.object(bn, "leggi_gate", return_value=None):  # mai il Sonar vero
                self.assertEqual(bn.esegui(d, gate=None), "togli")


if __name__ == "__main__":
    unittest.main()
