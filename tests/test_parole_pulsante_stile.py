import unittest
from pathlib import Path

FOGLIO = (Path(__file__).resolve().parent.parent / "templates" / "office" / "claude_sala.css").read_text(encoding="utf-8")


class TestParolePulsanteStile(unittest.TestCase):
    def blocco(self):
        return FOGLIO.split("#traduttore {", 1)[1].split("}", 1)[0]

    def test_il_testo_usa_il_colore_della_pagina(self):
        self.assertIn("color: var(--text)", self.blocco())

    def test_ha_un_bordo_come_gli_altri_pulsanti(self):
        self.assertIn("border: 1px solid var(--line)", self.blocco())

    def test_acceso_si_distingue_dallo_spento(self):
        self.assertIn('#traduttore[aria-pressed="true"]', FOGLIO)


if __name__ == "__main__":
    unittest.main()
