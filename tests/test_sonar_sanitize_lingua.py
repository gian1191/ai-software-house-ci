import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


import sys
import tempfile

sys.path.insert(0, str(BASE))
from tools import sanitize  # noqa: E402


class TestSonarSanitizeLingua(unittest.TestCase):
    def test_nome_con_cartelle_rifiutato(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertFalse(sanitize.ensure_html_lang(cartella, "../fuori.html"))

    def test_nome_buono_scrive_la_lingua(self):
        with tempfile.TemporaryDirectory() as cartella:
            pagina = Path(cartella) / "index.html"
            pagina.write_text("<html><body>ciao</body></html>")
            self.assertTrue(sanitize.ensure_html_lang(cartella, "index.html"))
            self.assertIn('lang="it"', pagina.read_text())


if __name__ == "__main__":
    unittest.main()
