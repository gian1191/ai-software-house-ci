import tempfile
import unittest
from pathlib import Path

from tools import archivio_ordini_sposta as modulo


class SpostaOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.radice = Path(temporanea.name).resolve()
        self.copia = self.radice / "copia"

    def ordine(self, testo: str) -> Path:
        file = self.radice / "a.txt"
        file.write_text(testo, encoding="utf-8")
        return file

    def test_sposta_con_copia_senza_sovrascrivere(self):
        arrivi = [modulo.sposta(self.ordine(t), "a.txt", self.radice / "la", self.copia) for t in ("uno", "due")]
        self.assertEqual(arrivi, ["a.txt", "a.2.txt"])
        self.assertEqual(len(list(self.copia.rglob("*.txt"))), 2)

    def test_elimina_lascia_la_copia(self):
        file = self.ordine("uno")
        modulo.elimina(file, "a.txt", self.copia)
        self.assertFalse(file.exists())
        self.assertEqual([f.read_text(encoding="utf-8") for f in self.copia.rglob("a.txt")], ["uno"])


if __name__ == "__main__":
    unittest.main()
