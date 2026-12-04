import tempfile
import unittest
from pathlib import Path

from tools import blocchi_gia_presenti as b
from tools.workspace import Edit


def _norm(p, radice):
    return p


class BlocchiGiaPresentiTest(unittest.TestCase):
    def test_aggiunta_gia_fatta(self):
        testo = '<script src="a.js"></script>\n<script src="b.js"></script>\n'
        self.assertTrue(b.gia_presente(testo, '<script src="a.js"></script>',
                                       '<script src="a.js"></script>\n<script src="b.js"></script>'))

    def test_aggiunta_non_ancora_fatta(self):
        self.assertFalse(b.gia_presente('<script src="a.js"></script>\n', '<script src="a.js"></script>',
                                        '<script src="a.js"></script>\n<script src="b.js"></script>'))

    def test_search_vuoto_o_uguale_non_conta(self):
        self.assertFalse(b.gia_presente("x", "", "x"))
        self.assertFalse(b.gia_presente("x", "x", "x"))

    def test_togli_sul_disco(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "i.html").write_text("a\nb\n")
            presente = Edit("i.html", "a", "a\nb")
            nuovo = Edit("i.html", "b", "b\nc")
            vuoto = Edit("n.js", "", "x")
            da_fare, presenti = b.togli_gia_presenti(Path(d), [presente, nuovo, vuoto], _norm)
            self.assertEqual(presenti, ["i.html"])
            self.assertEqual(da_fare, [nuovo, vuoto])


if __name__ == "__main__":
    unittest.main()
