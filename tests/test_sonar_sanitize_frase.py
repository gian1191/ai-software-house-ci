import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


import sys

sys.path.insert(0, str(BASE))
from tools import sanitize  # noqa: E402


class TestSonarSanitizeFrase(unittest.TestCase):
    def test_frase_a_meta_riconosciuta(self):
        self.assertIsNotNone(sanitize.DANGLING_SENTENCE_RE.search("Chiamaci al numero."))

    def test_frase_normale_non_riconosciuta(self):
        self.assertIsNone(sanitize.DANGLING_SENTENCE_RE.search("Siamo aperti tutti i giorni."))

    def test_testo_lungo_senza_punto(self):
        self.assertIsNone(sanitize.DANGLING_SENTENCE_RE.search("chiama " * 300))


if __name__ == "__main__":
    unittest.main()
