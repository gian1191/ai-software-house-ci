import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestDiagnosiPagina(unittest.TestCase):
    def test_il_programma_e_caricato_per_primo(self):
        self.assertIn("/static/diagnosi.js", HTML)
        primo = HTML.index("<script src=")
        self.assertEqual(primo, HTML.index('<script src="/static/diagnosi.js">'))


if __name__ == "__main__":
    unittest.main()
