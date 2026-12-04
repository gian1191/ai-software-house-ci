import tempfile
import unittest
from pathlib import Path

from tools import mypy_autofix

ERRORE = ('tools/x.py:2: error: Incompatible default for parameter "esegui" (default has type "None", '
          'parameter has type "Callable[[list[str]], int]")  [assignment]\n'
          'tools/x.py:2: note: PEP 484 prohibits implicit Optional.')


class TestMypyAutofix(unittest.TestCase):
    def test_riga_con_default_none(self):
        self.assertEqual(mypy_autofix.correggi_riga("def f(a, esegui: Callable[[list[str]], int] = None):", "esegui"),
                         "def f(a, esegui: Callable[[list[str]], int] | None = None):")

    def test_riga_gia_a_posto(self):
        self.assertIsNone(mypy_autofix.correggi_riga("def f(x: str | None = None):", "x"))
        self.assertIsNone(mypy_autofix.correggi_riga("def f(x=None):", "x"))

    def test_correggi_file(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "tools").mkdir()
            file = Path(cartella) / "tools" / "x.py"
            file.write_text("import x\ndef f(esegui: Callable[[list[str]], int] = None):\n    pass\n", encoding="utf-8")
            fatte = mypy_autofix.correggi(ERRORE, Path(cartella))
            self.assertEqual(len(fatte), 1)
            self.assertIn("int] | None = None", file.read_text(encoding="utf-8"))
            self.assertEqual(mypy_autofix.correggi(ERRORE, Path(cartella)), [])

    def test_percorso_fuori_dalla_cartella_ignorato(self):
        with tempfile.TemporaryDirectory() as cartella:
            fuori = ERRORE.replace("tools/x.py", "../x.py")
            self.assertEqual(mypy_autofix.correggi(fuori, Path(cartella)), [])


if __name__ == "__main__":
    unittest.main()
