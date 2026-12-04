import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.css").read_text(encoding="utf-8")


class TestSalaStile(unittest.TestCase):
    def test_i_campi_hanno_lo_stile_della_pagina(self):
        for pezzo in (".room-bar select", ".sala-filtri input[type=date]", ".sala-filtri button", "#claude-room select"):
            self.assertIn(pezzo, CSS)

    def test_usa_i_colori_della_pagina(self):
        blocco = CSS.split("#claude-room select, #claude-room input[type=search] {", 1)[1].split("}", 1)[0]
        for colore in ("var(--text)", "var(--bg)", "var(--line)"):
            self.assertIn(colore, blocco)

    def test_il_selettore_di_data_e_scuro(self):
        self.assertIn("color-scheme: dark", CSS)


if __name__ == "__main__":
    unittest.main()
