import os
import tempfile
import unittest
from pathlib import Path

from tools import rilancio


class TestRilanciataIl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        (self.runs / "s1").mkdir()
        self.segno = self.runs / "s1" / rilancio.SEGNO

    def metti_segno(self, quando):
        self.segno.touch()
        os.utime(self.segno, (quando, quando))

    def test_rilanciata_da_poco_e_senza_nuova_attivita(self):
        self.metti_segno(1000)
        self.assertEqual(rilancio.rilanciata_il(self.runs, "s1", 900, adesso=1100), 1000)

    def test_se_la_sessione_e_ripartita_non_e_piu_rilanciata(self):
        self.metti_segno(1000)
        self.assertIsNone(rilancio.rilanciata_il(self.runs, "s1", 1050, adesso=1100))

    def test_dopo_mezz_ora_torna_a_dire_com_e_davvero(self):
        self.metti_segno(1000)
        self.assertIsNone(rilancio.rilanciata_il(self.runs, "s1", 900, adesso=1000 + 1800))

    def test_mai_rilanciata(self):
        self.assertIsNone(rilancio.rilanciata_il(self.runs, "s1", 900, adesso=1100))


if __name__ == "__main__":
    unittest.main()
