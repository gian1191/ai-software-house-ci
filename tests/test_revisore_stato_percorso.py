import os
import tempfile
import unittest
from pathlib import Path

from tools import revisore_stato


class TestRevisoreStatoPercorso(unittest.TestCase):
    def test_non_scrive_fuori_dalla_radice(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as fuori:
            radice = Path(tmp)
            (radice / "runs").mkdir()
            os.symlink(fuori, radice / "runs" / "revisioni")
            self.assertFalse(revisore_stato.scrivi_stato(radice, "prova", "in corso"))
            self.assertEqual(os.listdir(fuori), [])

    def test_scrive_dentro_la_radice(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(revisore_stato.scrivi_stato(Path(tmp), "prova", "approvata", "ok"))
            self.assertEqual(revisore_stato.leggi_stato(Path(tmp))["stato"], "approvata")


if __name__ == "__main__":
    unittest.main()
