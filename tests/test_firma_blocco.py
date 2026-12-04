import tempfile
import unittest
from pathlib import Path

from tools import firma_blocco

FERMI = ["a: finito x FIRMA-SEARCH 8", "b: finito x FIRMA-SEARCH 12"]
MISTI = ["a: finito x FIRMA-SEARCH 8", "b: finito x approvato"]


class FirmaBloccoTest(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        (self.radice / "tools").mkdir()
        (self.radice / "tools/vecchio.py").write_text("x = 1\n", encoding="utf-8")

    def test_blocca_modifica_di_file_esistente(self):
        motivo = firma_blocco.motivo_blocco("Modifica tools/vecchio.py", FERMI, self.radice)
        self.assertIn("FIRMA-SEARCH", motivo)
        self.assertIn("tools/vecchio.py", motivo)

    def test_file_nuovo_parte(self):
        testo = "FILE NUOVO: tools/nuovo.py\nNon modificare altri file."
        self.assertEqual(firma_blocco.motivo_blocco(testo, FERMI, self.radice), "")

    def test_una_sola_firma_non_blocca(self):
        self.assertEqual(firma_blocco.motivo_blocco("Modifica tools/vecchio.py", MISTI, self.radice), "")

    def test_citare_senza_modificare(self):
        self.assertEqual(firma_blocco.file_esistenti_modificati("Usa tools/vecchio.py", self.radice), [])


if __name__ == "__main__":
    unittest.main()
