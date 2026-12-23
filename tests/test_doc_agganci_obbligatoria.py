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

    def test_nessuna_porta_ha_il_modo_solo_avviso(self):
        """S24: né la ricetta delle unioni, né il land, né il controllo stesso conoscono più DOC_OBBLIGATORIA=avviso."""
        self.assertFalse([p["nome"] for p in unione_pr.passi_pr(5, "claude/x", "/r", "R") if "DOC_OBBLIGATORIA" in str(p["comando"])])
        for file in ("tools/session_sync.sh", "tools/doc_obbligatoria.py", "tools/unione_pr.py", ".github/workflows/ci.yml"):
            self.assertNotIn("DOC_OBBLIGATORIA", (RADICE / file).read_text(encoding="utf-8"), file)

    def test_ogni_richiesta_ha_il_suo_passo_nei_controlli_e_ferma(self):
        testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        passi = [p for p in testo.split("\n      - ") if "tools.doc_obbligatoria" in p]
        self.assertEqual(len(passi), 1)
        self.assertIn('run: python -m tools.doc_obbligatoria --richiesta "$BASE_CONTROLLI"', passi[0])
        self.assertIn("if: ${{ github.event_name == 'pull_request' }}", passi[0])
        self.assertIn("BASE_REF: ${{ github.base_ref }}", passi[0])
        self.assertNotIn("continue-on-error", passi[0])
        self.assertLess(testo.index("BASE_CONTROLLI="), testo.index("tools.doc_obbligatoria"))


if __name__ == "__main__":
    unittest.main()
