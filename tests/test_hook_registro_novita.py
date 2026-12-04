#!/usr/bin/env python3
"""Test per tools/hooks/registro_novita.py"""
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Aggiunge tools/hooks al path per importare registro_novita
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import registro_novita


class TestHookRegistroNovita(unittest.TestCase):
    """Test per la funzione decidi di registro_novita.py"""

    def test_comando_estraneo(self):
        """Comando estraneo (es. echo hello) → None"""
        self.assertIsNone(registro_novita.decidi("echo hello", ["src/x.py"], 0))
        self.assertIsNone(registro_novita.decidi("ls -la", ["src/x.py"], 0))
        self.assertIsNone(registro_novita.decidi("git status", ["src/x.py"], 0))

    def test_solo_test_cambiati(self):
        """Solo file di test cambiati → None"""
        self.assertIsNone(registro_novita.decidi("git commit -m x", ["tests/test_x.py"], 0))
        self.assertIsNone(registro_novita.decidi("session_sync.sh land", ["tests/test_x.py", "tests/test_y.py"], 0))

    def test_solo_documenti_cambiati(self):
        """Solo documenti cambiati → None"""
        self.assertIsNone(registro_novita.decidi("git commit -m x", ["docs/ARCHITETTURA.md"], 0))
        self.assertIsNone(registro_novita.decidi("session_sync.sh land", ["docs/guida/01-cosa-fa.md"], 0))
        self.assertIsNone(registro_novita.decidi("session_sync.sh land", ["README.md"], 0))

    def test_land_con_riga_ok(self):
        """Land con almeno una riga aggiunta nel registro → None"""
        self.assertIsNone(registro_novita.decidi("session_sync.sh land", ["src/x.py"], 1))
        self.assertIsNone(registro_novita.decidi("./session_sync.sh land", ["src/x.py"], 2))
        self.assertIsNone(registro_novita.decidi("git commit -m x && session_sync.sh land", ["src/x.py"], 1))

    def test_land_senza_riga_bloccato(self):
        """Land senza righe aggiunte nel registro → blocca"""
        risultato = registro_novita.decidi("session_sync.sh land", ["src/x.py"], 0)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("Manca una riga nel registro delle novità", risultato[1])
        self.assertIn("07-novita-reverse-e-controlli.md", risultato[1])

        risultato = registro_novita.decidi("./session_sync.sh land", ["src/main.py"], 0)
        self.assertEqual(risultato[0], "blocca")

    def test_commit_senza_riga_avvisa(self):
        """Commit senza righe aggiunte nel registro → avvisa"""
        risultato = registro_novita.decidi("git commit -m x", ["src/x.py"], 0)
        self.assertEqual(risultato[0], "avvisa")
        self.assertIn("Manca una riga nel registro delle novità", risultato[1])

        risultato = registro_novita.decidi("git -C /path commit -m y", ["src/y.py"], 0)
        self.assertEqual(risultato[0], "avvisa")

    def test_land_con_righe_multiple_ok(self):
        """Land con più righe aggiunte → None"""
        self.assertIsNone(registro_novita.decidi("session_sync.sh land", ["src/x.py"], 5))

    def test_commit_con_righe_ok(self):
        """Commit con righe aggiunte → None"""
        self.assertIsNone(registro_novita.decidi("git commit -m x", ["src/x.py"], 1))


class TestHookRegistroNovitaDaEvento(unittest.TestCase):
    """Test di integrazione per da_evento (mockato)"""

    @patch("registro_novita.comune")
    def test_da_evento_comando_estraneo(self, mock_comune):
        """Comando estraneo → None senza chiamate extra"""
        mock_comune.campo.return_value = "ls -la"
        risultato = registro_novita.da_evento({"tool_input": {"command": "ls -la"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)
        mock_comune.campo.assert_called_once()
        mock_comune.git.assert_not_called()

    @patch("registro_novita.comune")
    def test_da_evento_solo_test(self, mock_comune):
        """Solo test cambiati → None"""
        mock_comune.campo.return_value = "git commit -m x"
        mock_comune.git.return_value = "tests/test_x.py\n"
        risultato = registro_novita.da_evento({"tool_input": {"command": "git commit -m x"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)

    @patch("registro_novita.comune")
    def test_da_evento_land_con_riga(self, mock_comune):
        """Land con riga nel registro → None"""
        mock_comune.campo.return_value = "session_sync.sh land"
        mock_comune.git.side_effect = [
            "src/x.py\n",  # diff --cached
            "",            # diff
            "",            # diff origin/main...HEAD
            "+nuova riga\n"  # diff registro
        ]
        risultato = registro_novita.da_evento({"tool_input": {"command": "session_sync.sh land"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)

    @patch("registro_novita.comune")
    def test_da_evento_land_senza_riga(self, mock_comune):
        """Land senza riga nel registro → blocca"""
        mock_comune.campo.return_value = "session_sync.sh land"
        mock_comune.git.side_effect = [
            "src/x.py\n",
            "",
            "",
            ""  # diff registro vuoto
        ]
        risultato = registro_novita.da_evento({"tool_input": {"command": "session_sync.sh land"}, "cwd": "/tmp"})
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("Manca una riga nel registro delle novità", risultato[1])

    @patch("registro_novita.comune")
    def test_da_evento_commit_senza_riga(self, mock_comune):
        """Commit senza riga nel registro → avvisa"""
        mock_comune.campo.return_value = "git commit -m x"
        mock_comune.git.side_effect = [
            "src/x.py\n",
            "",
            "",
            ""
        ]
        risultato = registro_novita.da_evento({"tool_input": {"command": "git commit -m x"}, "cwd": "/tmp"})
        self.assertEqual(risultato[0], "avvisa")


if __name__ == "__main__":
    unittest.main()
