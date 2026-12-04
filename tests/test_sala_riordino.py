"""Sala controllo riordinata: filtri in righe separate, periodo e giorno che si nascondono a vicenda."""

import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
PAGINE = (OFFICE / "sala_pagine.js").read_text(encoding="utf-8")
RILANCIA = (OFFICE / "rilancia_pulsante.js").read_text(encoding="utf-8")
CSS = (OFFICE / "claude_sala.css").read_text(encoding="utf-8")


class TestSalaRiordino(unittest.TestCase):
    def test_periodo_e_giorno_si_nascondono_a_vicenda(self):
        self.assertIn("periodo.hidden = Boolean(stato.data)", PAGINE)
        self.assertIn("giorno.hidden = Boolean(stato.periodo)", PAGINE)

    def test_si_puo_togliere_il_filtro(self):
        self.assertIn("Togli filtro", PAGINE)

    def test_ogni_gruppo_ha_la_sua_riga_con_etichetta(self):
        self.assertIn('"Mostra:"', PAGINE)
        self.assertIn("Rilancia le sessioni non riuscite:", RILANCIA)
        for sorgente in (PAGINE, RILANCIA):
            self.assertIn('className = "sala-filtri"', sorgente)

    def test_lo_stile_rispetta_hidden_e_la_scheda_claude(self):
        self.assertIn(".sala-filtri[hidden]", CSS)
        self.assertIn(".room-panel.claude-aperto .sala-filtri", CSS)


if __name__ == "__main__":
    unittest.main()
