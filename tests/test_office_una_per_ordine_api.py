import unittest
from pathlib import Path

TESTO = (Path(__file__).resolve().parent.parent / "tools" / "visual_office.py").read_text(encoding="utf-8")


class TestUnaPerOrdineApi(unittest.TestCase):
    def test_import_della_funzione_unica(self):
        self.assertIn("from tools.sessione_unica_pagina import elenco_pagina", TESTO)

    def test_snapshot_usa_la_funzione_unica(self):
        self.assertIn('"sessions": elenco_pagina(summaries, scartate)', TESTO)

    def test_api_sessions_usa_la_funzione_unica(self):
        self.assertIn("self.send_json(elenco_pagina(office.summaries(), scartate))", TESTO)
        self.assertNotIn("marca(", TESTO)


if __name__ == "__main__":
    unittest.main()
