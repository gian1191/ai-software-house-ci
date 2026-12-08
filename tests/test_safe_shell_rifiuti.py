"""Copertura dei rifiuti e degli errori di tools/safe_shell.py (comandi sicuri, percorsi, timeout)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import safe_shell


class RifiutiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wt = Path(tmp.name)

    def esegui(self, comando):
        with self.assertLogs(safe_shell._logger, "WARNING"):
            return safe_shell.run_allowed(self.wt, comando)

    def test_sintassi_non_valida(self):
        r = self.esegui("ls 'aperta")
        self.assertFalse(r["ok"])
        self.assertIn("sintassi non valida", r["output"])

    def test_comando_vuoto(self):
        self.assertIn("comando vuoto", self.esegui("   ")["output"])

    def test_comando_non_in_whitelist(self):
        self.assertIn("rm non consentito", self.esegui("rm x")["output"])

    def test_git_sottocomando_non_consentito_o_mancante(self):
        self.assertIn("sotto-comando non consentito", self.esegui("git push")["output"])
        self.assertIn("sotto-comando non consentito", self.esegui("git")["output"])

    def test_python_solo_unittest_dei_test(self):
        self.assertIn("forma non consentita", self.esegui("python script.py")["output"])
        self.assertIn("forma non consentita", self.esegui("python -m unittest altro.modulo")["output"])

    def test_opzioni_pericolose(self):
        self.assertIn("opzione non consentita", self.esegui("git diff --output=x")["output"])
        self.assertIn("opzione non consentita", self.esegui("ls -d/etc")["output"])

    def test_percorsi_assoluti_o_con_punti(self):
        self.assertIn("percorso non sicuro /etc", self.esegui("ls /etc")["output"])
        self.assertIn("percorso non sicuro ../x", self.esegui("ls ../x")["output"])

    def test_percorso_che_esce_dal_worktree_tramite_link(self):
        with tempfile.TemporaryDirectory() as fuori:
            (self.wt / "link").symlink_to(fuori)
            r = self.esegui("ls link")
        self.assertIn("percorso fuori dal worktree link", r["output"])

    def test_grep_salta_il_testo_di_ricerca(self):
        (self.wt / "a.txt").write_text("ciao\n", encoding="utf-8")
        r = safe_shell.run_allowed(self.wt, "grep ciao a.txt")
        self.assertTrue(r["ok"])
        self.assertIn("ciao", r["output"])
        r = safe_shell.run_allowed(self.wt, "grep -n ciao a.txt")
        self.assertTrue(r["ok"])


class EsecuzioneTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wt = Path(tmp.name)

    def test_timeout(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("ls", 1)), \
                self.assertLogs(safe_shell._logger, "WARNING"):
            r = safe_shell.run_allowed(self.wt, "ls")
        self.assertEqual(r, {"ok": False, "output": "Comando rifiutato: timeout scaduto"})

    def test_errore_di_esecuzione(self):
        with mock.patch.object(subprocess, "run", side_effect=OSError("boom")), \
                self.assertLogs(safe_shell._logger, "WARNING"):
            r = safe_shell.run_allowed(self.wt, "ls")
        self.assertFalse(r["ok"])
        self.assertIn("errore di esecuzione: boom", r["output"])

    def test_output_lungo_tagliato_in_coda(self):
        finto = mock.Mock(stdout="a" * 50 + "FINE", stderr="")
        with mock.patch.object(subprocess, "run", return_value=finto):
            r = safe_shell.run_allowed(self.wt, "ls", tail=10)
        self.assertEqual(r, {"ok": True, "output": "a" * 6 + "FINE"})


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
