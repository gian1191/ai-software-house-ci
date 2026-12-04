import tempfile
import unittest
from pathlib import Path

from tools.percorsi_ordini import cartella_ordini


class TestPercorsiOrdini(unittest.TestCase):
    def test_senza_cartella_nuova_usa_la_vecchia(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cartella_ordini(Path(d)), Path(d) / "cotti-ordini")

    def test_con_cartella_nuova_usa_la_nuova(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ordini-casa").mkdir()
            self.assertEqual(cartella_ordini(Path(d)), Path(d) / "ordini-casa")


if __name__ == "__main__":
    unittest.main()
