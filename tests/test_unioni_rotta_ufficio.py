import tempfile
import unittest
from pathlib import Path

import tools.unioni_stato as unioni_stato


class TestUnioniRottaUfficio(unittest.TestCase):
    def test_rotta_presente_in_visual_office(self):
        testo = Path("tools/visual_office.py").read_text(encoding="utf-8")
        idx_unioni = testo.index('if path == "/api/unioni":')
        idx_pr = testo.index('if path == "/api/pr-aperte":')
        self.assertLess(idx_unioni, idx_pr)

    def test_leggi_unioni_restituisce_stato(self):
        with tempfile.TemporaryDirectory() as tmp:
            risultato = unioni_stato.leggi_unioni(Path(tmp))
        self.assertIn("stato", risultato)


if __name__ == "__main__":
    unittest.main()
