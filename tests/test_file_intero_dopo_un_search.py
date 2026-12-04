import unittest
from pathlib import Path

TESTO = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")


class FileInteroDopoUnSearchTest(unittest.TestCase):
    def test_niente_retry_dei_soli_blocchi_scartati(self):
        self.assertNotIn("Rimanda SOLO i blocchi scartati", TESTO)

    def test_chiede_subito_il_file_intero(self):
        self.assertIn("SEARCH sbagliato: chiedo il file intero", TESTO)
        self.assertNotIn("SEARCH sbagliato due volte", TESTO)


if __name__ == "__main__":
    unittest.main()
