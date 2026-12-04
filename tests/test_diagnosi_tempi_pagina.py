import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestDiagnosiTempiPagina(unittest.TestCase):
    def test_ordine_script_diagnosi_tempi(self):
        # diagnosi.js deve essere il primo script
        primo = HTML.index("<script src=")
        self.assertEqual(primo, HTML.index('<script src="/static/diagnosi.js">'))

        # diagnosi_tempi.js deve venire dopo diagnosi.js
        idx_diagnosi = HTML.index('<script src="/static/diagnosi.js">')
        idx_tempi = HTML.index('<script src="/static/diagnosi_tempi.js">')
        self.assertGreater(idx_tempi, idx_diagnosi)

        # diagnosi_tempi.js deve venire prima di office.js
        idx_office = HTML.index('<script src="/static/office.js">')
        self.assertLess(idx_tempi, idx_office)


if __name__ == "__main__":
    unittest.main()
