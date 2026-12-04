import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestSenzaStriscia(unittest.TestCase):
    def test_il_codice_della_striscia_non_c_e_piu(self):
        for pezzo in ("loadStrip", "claude-strip"):
            self.assertNotIn(pezzo, JS)

    def test_il_resto_della_scheda_claude_c_e_ancora(self):
        self.assertIn("async function loadClaude", JS)


if __name__ == "__main__":
    unittest.main()
