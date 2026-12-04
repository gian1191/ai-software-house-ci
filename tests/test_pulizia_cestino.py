import tempfile
import unittest
from pathlib import Path

from tools import pulizia_cestino


class PuliziaCestinoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.cestino = self.cwd / "runs" / "cestino-sessioni"
        for giorno in ("20261110", "20261112", "20261115", "20261121"):
            (self.cestino / giorno / "sessione-x").mkdir(parents=True)
        (self.cestino / "note").mkdir()

    def test_senza_applica_mostra_soltanto(self):
        righe = pulizia_cestino.passo(self.cwd, "20261121")
        self.assertEqual(len(righe), 2)
        self.assertTrue(all(r.startswith("Toglierei") for r in righe))
        self.assertTrue((self.cestino / "20261110").exists())

    def test_con_applica_toglie_solo_le_vecchie(self):
        registro = []
        pulizia_cestino.passo(self.cwd, "20261121", applica=True, registra=registro.extend)
        self.assertFalse((self.cestino / "20261110").exists())
        self.assertFalse((self.cestino / "20261112").exists())
        self.assertTrue((self.cestino / "20261115").exists())
        self.assertTrue((self.cestino / "20261121").exists())
        self.assertTrue((self.cestino / "note").exists())
        self.assertEqual(len(registro), 2)

    def test_giorni_recenti_restano(self):
        self.assertEqual(pulizia_cestino.passo(self.cwd, "20261117", applica=True), ["Svuoto la cartella del cestino 20261110 (1 sessioni): più vecchia di 7 giorni."])
        self.assertTrue((self.cestino / "20261115").exists())

    def test_senza_cestino_o_data_storta_non_fa_niente(self):
        self.assertEqual(pulizia_cestino.passo(self.cwd / "altro", "20261121"), [])
        self.assertEqual(pulizia_cestino.passo(self.cwd, "boh"), [])


if __name__ == "__main__":
    unittest.main()
