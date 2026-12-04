"""Quando la squadra del PM fallisce, il motivo vero finisce nel registro."""

from __future__ import annotations

import unittest
from unittest.mock import Mock

from tools.squad_pm import scrivi_con_squadra


class TestMotivoNelRegistro(unittest.TestCase):
    def test_il_motivo_e_nel_registro_e_la_frase_non_cambia(self):
        emit = Mock()
        run_squad = Mock(side_effect=ValueError("Planner non ha prodotto sotto-domande valide"))
        with self.assertLogs("squad_pm", level="WARNING") as registro:
            risultato = scrivi_con_squadra("t", "c", Mock(), run_squad, emit)
        self.assertIsNone(risultato)
        self.assertIn("ValueError", registro.output[0])
        self.assertIn("sotto-domande", registro.output[0])
        emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")


if __name__ == "__main__":
    unittest.main()
