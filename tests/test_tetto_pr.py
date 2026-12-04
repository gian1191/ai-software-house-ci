import tempfile
import unittest
from pathlib import Path

from tools import tetto_pr


class TettoPrTest(unittest.TestCase):
    def test_senza_file_vale_cinque(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(tetto_pr.leggi_tetto(Path(cartella)), 5)

    def test_legge_il_numero_dal_file(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "tetto-pr.txt").write_text("7\n", encoding="utf-8")
            self.assertEqual(tetto_pr.leggi_tetto(Path(cartella)), 7)

    def test_file_non_valido_vale_cinque(self):
        with tempfile.TemporaryDirectory() as cartella:
            for testo in ("abc", "0", "-3", ""):
                (Path(cartella) / "tetto-pr.txt").write_text(testo, encoding="utf-8")
                self.assertEqual(tetto_pr.leggi_tetto(Path(cartella)), 5)

    def test_pieno(self):
        self.assertFalse(tetto_pr.pieno(4))
        self.assertTrue(tetto_pr.pieno(5))
        self.assertTrue(tetto_pr.pieno(6, 5))
        self.assertFalse(tetto_pr.pieno(5, 6))


if __name__ == "__main__":
    unittest.main()
