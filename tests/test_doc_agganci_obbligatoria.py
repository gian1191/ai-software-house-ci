import unittest
from pathlib import Path

from tools import unione_pr

RADICE = Path(__file__).resolve().parents[1]


class AgganciTest(unittest.TestCase):
    def test_land_lancia_i_due_controlli_prima_dei_test(self):
        sh = (RADICE / "tools" / "session_sync.sh").read_text()
        self.assertIn("tools.doc_obbligatoria", sh)
        self.assertIn("tools.doc_costanti", sh)
        self.assertLess(sh.index("tools.doc_obbligatoria"), sh.index('eval "$TEST_CMD"'))

    def test_la_casa_li_lancia_prima_della_revisione(self):
        passi = unione_pr.passi_pr(5, "claude/x", "/r", "R")
        nomi = [p["nome"] for p in passi]
        self.assertLess(nomi.index("documentazione obbligatoria"), nomi.index("revisione firmata"))
        self.assertLess(nomi.index("numeri nei documenti"), nomi.index("revisione firmata"))
        passo = passi[nomi.index("documentazione obbligatoria")]
        self.assertIn("DOC_OBBLIGATORIA=avviso", passo["comando"])
        pubblica = passi[nomi.index("pubblica")]
        self.assertIn("DOC_OBBLIGATORIA=avviso", pubblica["comando"])


if __name__ == "__main__":
    unittest.main()
