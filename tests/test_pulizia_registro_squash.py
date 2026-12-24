import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import tools.pulizia_automatica as pa


def _git(cwd, *args, env=None):
    e = os.environ.copy()
    e.update(env or {})
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env=e)


class TestSquashERegistro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.origin = Path(self.tmp) / "origin.git"
        self.clone = Path(self.tmp) / "clone"
        subprocess.run(["git", "init", "--bare", str(self.origin)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(self.origin), str(self.clone)], check=True, capture_output=True)
        _git(self.clone, "config", "user.email", "t@t.com")
        _git(self.clone, "config", "user.name", "Tester")
        (self.clone / "a.txt").write_text("base\n")
        _git(self.clone, "add", "a.txt")
        _git(self.clone, "commit", "-m", "base")
        _git(self.clone, "branch", "-M", "main")
        _git(self.clone, "push", "-u", "origin", "main")
        vecchio = int(time.time()) - 10 * 3600
        self.vecchio = {"GIT_AUTHOR_DATE": f"@{vecchio}", "GIT_COMMITTER_DATE": f"@{vecchio}"}

    def _ramo_con_squash(self):
        _git(self.clone, "checkout", "-b", "ai-house/x")
        (self.clone / "b.txt").write_text("uno\n")
        _git(self.clone, "add", "b.txt")
        _git(self.clone, "commit", "-m", "uno", env=self.vecchio)
        (self.clone / "b.txt").write_text("uno\ndue\n")
        _git(self.clone, "commit", "-am", "due", env=self.vecchio)
        _git(self.clone, "push", "origin", "ai-house/x")
        _git(self.clone, "checkout", "main")
        _git(self.clone, "merge", "--squash", "ai-house/x")
        _git(self.clone, "commit", "-m", "squash")
        _git(self.clone, "push", "origin", "main")
        _git(self.clone, "fetch", "origin")

    def test_ramo_unito_con_squash_e_coperto(self):
        self._ramo_con_squash()
        self.assertTrue(pa._coperto_da_main(self.clone, "ai-house/x"))
        self.assertFalse(pa._has_new_work(self.clone, "origin/ai-house/x"))

    def test_ramo_con_lavoro_nuovo_non_e_coperto(self):
        _git(self.clone, "checkout", "-b", "ai-house/y")
        (self.clone / "c.txt").write_text("nuovo\n")
        _git(self.clone, "add", "c.txt")
        _git(self.clone, "commit", "-m", "nuovo")
        _git(self.clone, "push", "origin", "ai-house/y")
        _git(self.clone, "fetch", "origin")
        self.assertFalse(pa._coperto_da_main(self.clone, "ai-house/y"))
        self.assertTrue(pa._has_new_work(self.clone, "origin/ai-house/y"))

    def test_gh_che_fallisce_non_cancella_e_scrive_perche(self):
        self._ramo_con_squash()
        fallito = subprocess.CompletedProcess(["gh"], 1, "", "token scaduto")
        reale = pa._run

        def finto(cmd, cwd, check=False):
            return fallito if cmd[0] == "gh" else reale(cmd, cwd, check)

        with mock.patch.object(pa, "_run", finto):
            self.assertEqual(pa.piano(self.clone), [])
        log = pa.file_registro(self.clone).read_text()
        self.assertIn("token scaduto", log)
        ls = _git(self.clone, "ls-remote", "--heads", "origin", "ai-house/x")
        self.assertNotEqual(ls.stdout.strip(), "")

    def test_errore_di_chiusura_pr_finisce_nel_registro(self):
        lavori = [{"ramo": "ai-house/x", "azione": "chiudi_pr", "motivo": "m", "pr": 7}]
        reale = pa._run

        def finto(cmd, cwd, check=False):
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, 1, "", "permesso negato")
            return reale(cmd, cwd, check)

        with mock.patch.object(pa, "_run", finto):
            pa.esegui(lavori, self.clone, scrivi=lambda _t: None)
        self.assertIn("permesso negato", pa.file_registro(self.clone).read_text())

    def test_programma_mancante_non_solleva(self):
        r = pa._run(["programma-che-non-esiste-xyz"], self.clone)
        self.assertEqual(r.returncode, 127)

    def test_programma_mancante_con_una_cartella_chiusa_nel_path(self):
        with mock.patch.object(pa.subprocess, "run", side_effect=PermissionError(1, "Operation not permitted")):
            self.assertEqual(pa._run(["programma-che-non-esiste-xyz"], self.clone).returncode, 127)


if __name__ == "__main__":
    unittest.main()
