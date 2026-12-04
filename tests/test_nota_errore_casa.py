import unittest
from pathlib import Path

SORGENTE = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")


class TestNotaErroreCasa(unittest.TestCase):
    def test_la_casa_usa_la_nota_del_rilancio(self):
        self.assertIn("nota_errore.riga_nota(os.environ)", SORGENTE)

    def test_import_presente(self):
        self.assertIn("nota_errore", SORGENTE)
        self.assertIn("from tools import", SORGENTE)


if __name__ == "__main__":
    unittest.main()
