import datetime
import tempfile
import unittest
from pathlib import Path

from tools import spezzatore_tetto


class SpezzatoreTettoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = Path(self.tmp.name)
        self.oggi = datetime.date(2025, 1, 15)
        self.domani = datetime.date(2025, 1, 16)

    def tearDown(self):
        self.tmp.cleanup()

    def test_senza_file_fatte_zero_rimaste_sei(self):
        self.assertEqual(spezzatore_tetto.fatte(self.cartella, self.oggi), 0)
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.oggi), 6)

    def test_registra_due_aumenta_conteggio_e_rimaste_calano(self):
        self.assertEqual(spezzatore_tetto.registra(self.cartella, 2, self.oggi), 2)
        self.assertEqual(spezzatore_tetto.fatte(self.cartella, self.oggi), 2)
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.oggi), 4)

    def test_conteggio_giorno_non_conta_per_giorno_dopo(self):
        spezzatore_tetto.registra(self.cartella, 3, self.oggi)
        self.assertEqual(spezzatore_tetto.fatte(self.cartella, self.oggi), 3)
        self.assertEqual(spezzatore_tetto.fatte(self.cartella, self.domani), 0)
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.domani), 6)

    def test_tetto_mai_negativo(self):
        spezzatore_tetto.registra(self.cartella, 6, self.oggi)
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.oggi), 0)
        spezzatore_tetto.registra(self.cartella, 3, self.oggi)  # totale 9
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.oggi), 0)

    def test_file_testo_non_numerico_conta_zero(self):
        file_conteggio = self.cartella / f"conteggio-{self.oggi.isoformat()}.txt"
        file_conteggio.write_text("non-un-numero", encoding="utf-8")
        self.assertEqual(spezzatore_tetto.fatte(self.cartella, self.oggi), 0)
        self.assertEqual(spezzatore_tetto.rimaste(self.cartella, self.oggi), 6)


if __name__ == "__main__":
    unittest.main()
