import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from tools import spezzatore


class ClaudeNonNelPath(unittest.TestCase):
    def test_se_claude_manca_dal_path_si_usa_la_cartella_locale(self):
        def falso_trova(nome, path_env, home):
            return home + "/.local/bin/claude" if nome == "claude" else None

        with mock.patch.object(spezzatore.trova_eseguibile, "trova", falso_trova), \
                mock.patch.object(spezzatore.Path, "home", return_value=spezzatore.Path("/casa")):
            self.assertEqual(spezzatore.trova_claude(), "/casa/.local/bin/claude")

    def test_senza_claude_resta_il_nome_semplice(self):
        with mock.patch.object(spezzatore.trova_eseguibile, "trova", return_value=None):
            self.assertEqual(spezzatore.trova_claude(), "claude")

    def test_claude_introvabile_non_manda_in_errore_il_giro(self):
        def esegui(*a, **k):
            raise FileNotFoundError("claude")

        self.assertEqual(spezzatore.chiedi_a_claude("x", esegui=esegui), "")

    def test_tempo_scaduto_da_stringa_vuota(self):
        def esegui(*a, **k):
            raise subprocess.TimeoutExpired("claude", 900)

        self.assertEqual(spezzatore.chiedi_a_claude("x", esegui=esegui), "")

    def test_risposta_normale(self):
        esegui = lambda *a, **k: SimpleNamespace(returncode=0, stdout=" ok \n")
        self.assertEqual(spezzatore.chiedi_a_claude("x", esegui=esegui), "ok")


if __name__ == "__main__":
    unittest.main()
