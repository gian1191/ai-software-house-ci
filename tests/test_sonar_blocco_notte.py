import tempfile
import unittest
from pathlib import Path

from tools import sonar_blocco_notte


class TestSonarBloccoNotte(unittest.TestCase):
    def test_senza_blocco_non_fa_niente(self):
        self.assertEqual(sonar_blocco_notte.decidi(False, 0, True)[0], "niente")

    def test_verde_toglie(self):
        self.assertEqual(sonar_blocco_notte.decidi(True, 0.1, True)[0], "togli")

    def test_rosso_tiene_anche_dopo_ore(self):
        self.assertEqual(sonar_blocco_notte.decidi(True, 50, False)[0], "tieni")

    def test_nessuna_risposta_tiene_prima_di_6_ore(self):
        self.assertEqual(sonar_blocco_notte.decidi(True, 5, None)[0], "tieni")

    def test_nessuna_risposta_toglie_dopo_6_ore(self):
        self.assertEqual(sonar_blocco_notte.decidi(True, 6, None)[0], "togli")

    def test_esegui_toglie_il_file_se_verde(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            blocco = Path(d) / "runs" / "sonar-blocco.txt"
            blocco.write_text("x", encoding="utf-8")
            self.assertEqual(sonar_blocco_notte.esegui(d, gate=True), "togli")
            self.assertFalse(blocco.exists())

    def test_esegui_tiene_il_file_se_rosso(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            blocco = Path(d) / "runs" / "sonar-blocco.txt"
            blocco.write_text("x", encoding="utf-8")
            self.assertEqual(sonar_blocco_notte.esegui(d, gate=False), "tieni")
            self.assertTrue(blocco.exists())


if __name__ == "__main__":
    unittest.main()
