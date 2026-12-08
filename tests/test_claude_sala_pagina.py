import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestSalaClaudeInPagina(unittest.TestCase):
    def test_il_pulsante_e_nella_sala_controllo(self):
        self.assertIn('data-filter="claude"', HTML)
        self.assertLess(HTML.index('data-filter="all"'), HTML.index('data-filter="claude"'))

    def test_c_e_lo_spazio_della_scheda_e_non_la_striscia(self):
        self.assertIn('id="claude-room"', HTML)
        self.assertNotIn("claude-strip", HTML)

    def test_stile_e_programma_sono_caricati(self):
        self.assertIn("/static/claude_sala.css", HTML)
        self.assertIn("claude_sala.js", PEZZI)


if __name__ == "__main__":
    unittest.main()
