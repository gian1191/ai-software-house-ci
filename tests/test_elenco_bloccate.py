import tempfile
import unittest
from pathlib import Path

from tools import elenco_bloccate, fila_casa

FILA = (
    "a.txt\n"
    "# b.txt (IN ATTESA: dopo a in main; BLOCCATO-FINO-OK-TITOLARE)\n"
    "# c.txt (IN ATTESA: dopo a in main)\n"
    "# nota libera BLOCCATO-FINO-OK-TITOLARE\n"
)


class TestElencoBloccate(unittest.TestCase):
    def test_elenca_solo_le_attese_marcate(self):
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            self.assertEqual(elenco_bloccate.bloccate(runs), [])
            cartella = runs / fila_casa.CARTELLA
            cartella.mkdir()
            fila = cartella / "fila.txt"
            fila.write_text(FILA, encoding="utf-8")
            self.assertEqual(elenco_bloccate.bloccate(runs), ["b.txt"])
            self.assertEqual(fila.read_text(encoding="utf-8"), FILA)


if __name__ == "__main__":
    unittest.main()
