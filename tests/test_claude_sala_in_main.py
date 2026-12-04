import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.js").read_text(encoding="utf-8")


class TestClaudeSalaInMain(unittest.TestCase):
    def test_la_scheda_ha_l_elenco_gia_in_main(self):
        self.assertIn("Già in main", JS)

    def test_l_elenco_usa_i_commit_mandati_dal_server(self):
        self.assertIn("p.commit", JS)
        self.assertIn("c.titolo", JS)
        self.assertIn("c.quando", JS)


if __name__ == "__main__":
    unittest.main()
