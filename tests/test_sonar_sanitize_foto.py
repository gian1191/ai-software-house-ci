import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


import sys
import tempfile

sys.path.insert(0, str(BASE))
from tools import sanitize  # noqa: E402


class TestSonarSanitizeFoto(unittest.TestCase):
    def test_nome_con_cartelle_rifiutato(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(sanitize.attach_card_photos(cartella, "../fuori.html"), 0)
            self.assertEqual(sanitize.attach_card_photos(cartella, "a/b.html"), 0)

    def test_nome_buono_senza_file_da_zero(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(sanitize.attach_card_photos(cartella, "index.html"), 0)


if __name__ == "__main__":
    unittest.main()
