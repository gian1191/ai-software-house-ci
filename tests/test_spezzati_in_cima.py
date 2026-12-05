import tempfile
import unittest
from pathlib import Path

from tools import spezzatore_scrivi


class TestSpezzatiInCima(unittest.TestCase):
    def accoda(self, testo):
        with tempfile.TemporaryDirectory() as tmp:
            fila = Path(tmp).resolve() / "fila.txt"
            fila.write_text(testo, encoding="utf-8")
            spezzatore_scrivi.accoda(fila, ["g/1-a.txt", "g/2-b.txt"])
            return fila.read_text(encoding="utf-8").splitlines()

    def test_in_cima_dopo_le_note_iniziali(self):
        righe = self.accoda("# nota\n\nvecchio.txt\naltro.txt\n")
        self.assertEqual(righe[:3], ["# nota", "", "g/1-a.txt"])
        self.assertTrue(righe[3].startswith("# g/2-b.txt (IN ATTESA"))
        self.assertEqual(righe[4:], ["vecchio.txt", "altro.txt"])

    def test_fila_vuota(self):
        self.assertEqual("g/1-a.txt", self.accoda("")[0])


if __name__ == "__main__":
    unittest.main()
