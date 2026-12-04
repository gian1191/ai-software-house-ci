"""Test per il metodo analisi_app di HouseNodes."""
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import orchestrator


class TestAnalisiApp(unittest.TestCase):
    def setUp(self):
        self.nodes = orchestrator.HouseNodes.__new__(orchestrator.HouseNodes)
        self.state = {"task": "t", "run_dir": "/tmp/x"}

    @patch("orchestrator.visual_office.emit")
    @patch("tools.rea_tool.percorso_da_analizzare", return_value=None)
    def test_analisi_app_percorso_none(self, mock_percorso, mock_emit):
        """Se percorso_da_analizzare restituisce None, analisi_app restituisce stringa vuota."""
        result = self.nodes.analisi_app(self.state)
        self.assertEqual(result, "")
        mock_percorso.assert_called_once_with("t")
        mock_emit.assert_not_called()

    @patch("orchestrator.visual_office.emit")
    @patch("tools.rea_tool.percorso_da_analizzare", return_value="/fake/path")
    @patch("tools.rea_tool.analizza_app", return_value={"ok": False, "errore": "x"})
    def test_analisi_app_errore_rea(self, mock_analizza, mock_percorso, mock_emit):
        """Se analizza_app restituisce ok=False, il risultato contiene 'non riuscita'."""
        result = self.nodes.analisi_app(self.state)
        self.assertIn("non riuscita", result)
        self.assertIn("x", result)
        mock_percorso.assert_called_once_with("t")
        mock_analizza.assert_called_once()
        self.assertEqual(mock_emit.call_count, 2)


if __name__ == "__main__":
    unittest.main()
