import tempfile
import unittest
from pathlib import Path

from tools import unioni_stato


class TestUnioniStato(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        self.cartella = self.radice / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _land(self, testo):
        (self.cartella / "STATO-LAND.txt").write_text(testo, encoding="utf-8")

    def test_senza_file_e_sconosciuto(self):
        self.assertEqual(unioni_stato.leggi_unioni(self.radice)["stato"], "sconosciuto")

    def test_libero(self):
        self._land("2026-11-09 13:00:00\nLIBERO: nessuno sta unendo su main\nIn attesa del blocco: 0 land\n")
        self.assertEqual(unioni_stato.leggi_unioni(self.radice)["stato"], "libero")

    def test_sta_unendo_con_numero_pr(self):
        self._land("x\nOCCUPATO: sta unendo su main session_sync.sh land pr-187 (pid 1)\nIn attesa del blocco: 1 land\n")
        dati = unioni_stato.leggi_unioni(self.radice)
        self.assertEqual(dati["stato"], "unisce")
        self.assertEqual(dati["pr"], "187")

    def test_in_attesa_se_libero_ma_con_coda(self):
        self._land("x\nLIBERO: nessuno sta unendo su main\nIn attesa del blocco: 2 land\n")
        self.assertEqual(unioni_stato.leggi_unioni(self.radice)["stato"], "attesa")

    def test_fermo_vince_su_tutto_e_dice_il_motivo(self):
        self._land("x\nLIBERO: nessuno sta unendo su main\nIn attesa del blocco: 0 land\n")
        (self.cartella / "STOP-UNIONI.txt").write_text("test falliti su pr-9\naltro", encoding="utf-8")
        dati = unioni_stato.leggi_unioni(self.radice)
        self.assertEqual(dati["stato"], "fermo")
        self.assertEqual(dati["motivo"], "test falliti su pr-9")


if __name__ == "__main__":
    unittest.main()
