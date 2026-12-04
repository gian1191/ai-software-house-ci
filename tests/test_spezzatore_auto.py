import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import spezzatore_auto, spezzatore_tetto


class SpezzatoreAutoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cartella = Path(self.tmp.name)
        (self.cartella / "fila-stato.txt").write_text("a: avviato 1\n", encoding="utf-8")

    def test_tetto_raggiunto(self):
        tetto = self.cartella / "spezzatore-tetto"
        tetto.mkdir()
        (tetto / f"conteggio-{datetime.date.today().isoformat()}.txt").write_text("6", encoding="utf-8")
        with mock.patch.object(spezzatore_auto.spezzatore, "giro") as giro:
            self.assertEqual(spezzatore_auto.giro_auto(self.cartella), ["tetto di oggi raggiunto: riprovo domani"])
        giro.assert_not_called()

    def test_niente_da_spezzare(self):
        with mock.patch.object(spezzatore_auto.da_spezzare_elenco, "da_spezzare", return_value=[]):
            self.assertEqual(spezzatore_auto.giro_auto(self.cartella), ["nessun ordine da spezzare"])

    def test_spezzato_sale_il_conteggio(self):
        (self.cartella / "a.txt").write_text("ordine", encoding="utf-8")
        with mock.patch.object(spezzatore_auto.da_spezzare_elenco, "da_spezzare", return_value=["a"]), \
                mock.patch.object(spezzatore_auto.spezzatore, "giro", return_value=[("a", "spezzato in 2 ordini")]):
            righe = spezzatore_auto.giro_auto(self.cartella, chiama=lambda p: "")
        self.assertEqual(righe, ["a: spezzato in 2 ordini"])
        self.assertEqual(spezzatore_tetto.fatte(self.cartella / "spezzatore-tetto"), 1)
        self.assertIn("a: spezzato spezzato in 2 ordini", (self.cartella / "fila-stato.txt").read_text(encoding="utf-8"))

    def test_gia_spezzato_non_si_rifa(self):
        (self.cartella / "fila-stato.txt").write_text("a: spezzato x\n", encoding="utf-8")
        with mock.patch.object(spezzatore_auto.da_spezzare_elenco, "da_spezzare", return_value=["a"]):
            self.assertEqual(spezzatore_auto.giro_auto(self.cartella), ["nessun ordine da spezzare"])


if __name__ == "__main__":
    unittest.main()
