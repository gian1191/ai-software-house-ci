import subprocess
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class PuliziaTuttaJobTest(unittest.TestCase):
    def test_plist_lancia_pulizia_tutta(self):
        testo = (RADICE / "tools" / "pulizia_tutta.plist.esempio").read_text(encoding="utf-8")
        self.assertIn("tools.pulizia_tutta", testo)
        self.assertNotIn("tools.pulizia_automatica", testo)
        self.assertIn("com.ai-software-house.pulizia", testo)

    def test_il_vecchio_modello_del_job_lancia_pulizia_tutta(self):
        testo = (RADICE / "tools" / "pulizia_automatica.plist.esempio").read_text(encoding="utf-8")
        self.assertIn("tools.pulizia_tutta", testo)
        self.assertNotIn("-m</string><string>tools.pulizia_automatica", testo)

    def test_il_vecchio_installatore_usa_quello_nuovo(self):
        script = RADICE / "tools" / "pulizia_automatica_installa.sh"
        self.assertEqual(subprocess.run(["bash", "-n", str(script)]).returncode, 0)
        self.assertIn("pulizia_tutta_installa.sh", script.read_text(encoding="utf-8"))
        self.assertNotIn("pulizia_automatica.plist.esempio", script.read_text(encoding="utf-8"))

    def test_script_valido_ed_eseguibile(self):
        script = RADICE / "tools" / "pulizia_tutta_installa.sh"
        self.assertTrue(script.stat().st_mode & 0o111)
        self.assertEqual(subprocess.run(["bash", "-n", str(script)]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
