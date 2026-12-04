import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.css").read_text(encoding="utf-8")


class TestClaudeSalaCss(unittest.TestCase):
    def test_i_filtri_della_casa_spariscono_con_la_scheda_claude(self):
        self.assertIn(".room-panel.claude-aperto .sala-filtri", CSS)

    def test_la_regola_nasconde(self):
        blocco = CSS.split(".room-panel.claude-aperto .sala-filtri", 1)[1].split("}", 1)[0]
        self.assertIn("display: none", blocco)


if __name__ == "__main__":
    unittest.main()
