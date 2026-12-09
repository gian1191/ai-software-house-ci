# prova-di-regola
"""B72: CLAUDE.md dice che il lavoro parte dal ramo base, non più da origin/main."""
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class TestClaudeRamoBase(unittest.TestCase):
    def test_claude_nomina_il_ramo_base(self):
        testo = (RADICE / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("ramo base", testo)

    def test_claude_non_dice_piu_di_spingere_su_main(self):
        testo = (RADICE / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertNotIn("fa rebase su `origin/main`", testo)
        self.assertNotIn("spinge su `main` solo", testo)


if __name__ == "__main__":
    unittest.main()
