"""Test per tools/squad_pm.py con funzioni finte (mock)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import squad_pm
from tools.squad_pm import scrivi_con_squadra


class TestScriviConSquadra(unittest.TestCase):
    def test_risposta_valida_restituita(self):
        """Test: run_squad restituisce dizionario con final_answer non vuoto -> restituisce quel testo."""
        mock_run_squad = Mock(return_value={"final_answer": "Risposta della squadra"})
        mock_emit = Mock()
        mock_chiama = Mock()

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertEqual(risultato, "Risposta della squadra")
        mock_run_squad.assert_called_once_with("Domanda di test", "Contesto di test", mock_chiama)
        mock_emit.assert_not_called()

    def test_eccezione_restituisce_none_emit_chiamato(self):
        """Test: run_squad solleva eccezione -> restituisce None ed emit chiamato una volta."""
        mock_run_squad = Mock(side_effect=Exception("Errore di rete"))
        mock_emit = Mock()
        mock_chiama = Mock()

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertIsNone(risultato)
        mock_run_squad.assert_called_once_with("Domanda di test", "Contesto di test", mock_chiama)
        mock_emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")

    def test_final_answer_vuoto_restituisce_none_emit_chiamato(self):
        """Test: run_squad restituisce dizionario ma final_answer è vuoto/assente -> None ed emit chiamato."""
        # Caso 1: final_answer stringa vuota
        mock_run_squad = Mock(return_value={"final_answer": ""})
        mock_emit = Mock()
        mock_chiama = Mock()

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertIsNone(risultato)
        mock_emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")

        # Caso 2: final_answer assente
        mock_run_squad.reset_mock()
        mock_emit.reset_mock()
        mock_run_squad.return_value = {"altra_chiave": "valore"}

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertIsNone(risultato)
        mock_emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")

        # Caso 3: final_answer è None
        mock_run_squad.reset_mock()
        mock_emit.reset_mock()
        mock_run_squad.return_value = {"final_answer": None}

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertIsNone(risultato)
        mock_emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")

    def test_final_answer_solo_whitespace_restituisce_none_emit_chiamato(self):
        """Test: final_answer contiene solo whitespace -> considerato vuoto."""
        mock_run_squad = Mock(return_value={"final_answer": "   \n\t  "})
        mock_emit = Mock()
        mock_chiama = Mock()

        risultato = scrivi_con_squadra(
            task="Domanda di test",
            contesto="Contesto di test",
            chiama=mock_chiama,
            run_squad=mock_run_squad,
            emit=mock_emit
        )

        self.assertIsNone(risultato)
        mock_emit.assert_called_once_with("⚠️ La squadra non ha risposto: scrivo il task da solo")


class SegnoCheNonSiScrive(unittest.TestCase):
    def test_avvisa_nel_registro_senza_errore(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / squad_pm.FOGLIO_FALLITA).mkdir()  # al posto del foglio c'è una cartella
            with self.assertLogs(squad_pm.log, "WARNING") as registro:
                squad_pm.segna_fallita(cartella)
            self.assertIn("Segno squadra fallita non scritto", registro.output[0])
            self.assertFalse(squad_pm.gia_fallita(cartella))


if __name__ == "__main__":
    unittest.main()
