#!/usr/bin/env python3
"""Test per il collegamento tra revisione_land e revisione_land_firmata."""
import unittest
from unittest import mock
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tools.hooks import revisione_land


class TestRevisioneLandCollega(unittest.TestCase):
    """Test per da_evento con revisione firmata."""

    @mock.patch("tools.hooks.revisione_land.revisione_land_firmata.controlla")
    @mock.patch("tools.hooks.revisione_land.comune.git")
    @mock.patch("tools.hooks.revisione_land.comune.campo")
    def test_da_evento_con_land_restituisce_blocco(self, mock_campo, mock_git, mock_controlla):
        """da_evento con comando contenente session_sync.sh e land restituisce il blocco dal mock."""
        mock_campo.return_value = "session_sync.sh land tema-test"
        mock_git.return_value = "/percorso/.git"  # rev-parse --path-format=absolute --git-common-dir
        mock_controlla.return_value = ("blocca", "messaggio di test")

        evento = {"cwd": "/percorso", "tool_input": {"command": "session_sync.sh land tema-test"}}
        risultato = revisione_land.da_evento(evento)

        self.assertEqual(risultato, ("blocca", "messaggio di test"))
        mock_controlla.assert_called_once()
        args = mock_controlla.call_args[0]
        self.assertEqual(args[0], "session_sync.sh land tema-test")  # comando
        self.assertEqual(args[1], "/percorso")  # radice
        self.assertTrue(callable(args[2]))      # B32: commit e diff si misurano in work/<tema>, non nella cartella corrente
        self.assertIn(type(args[3]), (bytes, type(None)))  # chiave: None se manca, byte se esiste sul Mac
        self.assertEqual(mock_git.call_count, 1)  # dalla cartella corrente si legge solo dove sta la casa

    @mock.patch("tools.hooks.revisione_land.comune.campo")
    def test_da_evento_senza_session_sync_restituisce_none(self, mock_campo):
        """da_evento senza session_sync.sh nel comando restituisce None."""
        mock_campo.return_value = "echo ciao"

        evento = {"cwd": "/percorso", "tool_input": {"command": "echo ciao"}}
        risultato = revisione_land.da_evento(evento)

        self.assertIsNone(risultato)


if __name__ == "__main__":
    unittest.main()
