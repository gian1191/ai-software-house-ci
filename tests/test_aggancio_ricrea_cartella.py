import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import ricrea_cartella_lavoro

TESTO = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")


class AggancioRicreaCartellaTest(unittest.TestCase):
    def test_context_builder_la_usa(self):
        corpo = TESTO[TESTO.index("def context_builder"):]
        corpo = corpo[:corpo.index("\n    def ", 10)]
        self.assertIn("ricrea_cartella_lavoro.ricrea", corpo)
        self.assertIn("ricrea_cartella_lavoro, riscrittura_sicura", TESTO)  # import del modulo

    def test_cartella_assente_con_ramo_presente(self):
        with tempfile.TemporaryDirectory() as tmp:
            comandi = []

            def lancia(_cartella, *lista, **_):
                comandi.append(lista)
                return SimpleNamespace(returncode=0)

            esito = ricrea_cartella_lavoro.ricrea(Path(tmp), Path(tmp) / "wt", "ramo", lancia)
        self.assertEqual(esito, "ricreata")


if __name__ == "__main__":
    unittest.main()
