"""Ordine K68 (sessione L96): il lucchetto di git (tools/git-hooks/pre-push) vede i rami veri che partono.

Per questo non lo inganna un invio camuffato: un alias, `sh -c`, il nome in una variabile, la destinazione scritta
nelle impostazioni. Rifiuta anche un invio che tocca insieme più di un ramo protetto. L'invio in avanti di
`tools/session_sync.sh land` passa. Archivio finto, remoto finto, git vero, lucchetto acceso come lo accende
tools/install_git_hooks.sh.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.senza_pulizie_di_git import FOGLIO

RADICE = Path(__file__).resolve().parents[1]


class Lucchetto(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        casa = base / "casa"
        casa.mkdir()
        tolte = {k for k in os.environ if k.startswith("GIT_")}
        self.env = {**{k: v for k, v in os.environ.items() if k not in tolte}, "HOME": str(casa),
                    "XDG_CONFIG_HOME": str(casa / ".config"), "GIT_CONFIG_NOSYSTEM": "1", **FOGLIO}
        self.remoto, self.qui = base / "remoto.git", base / "qui"
        self.git(base, "init", "-q", "--bare", "-b", "main", str(self.remoto))
        self.git(base, "init", "-q", "-b", "main", str(self.qui))
        for chiave, valore in (("user.email", "t@t"), ("user.name", "t"), ("commit.gpgsign", "false")):
            self.git(self.qui, "config", chiave, valore)
        (self.qui / "tools" / "git-hooks").mkdir(parents=True)
        shutil.copy(RADICE / "tools" / "git-hooks" / "pre-push", self.qui / "tools" / "git-hooks" / "pre-push")
        shutil.copy(RADICE / "tools" / "install_git_hooks.sh", self.qui / "tools" / "install_git_hooks.sh")
        self.git(self.qui, "add", "-A")
        self.git(self.qui, "commit", "-qm", "uno")
        self.git(self.qui, "remote", "add", "origin", str(self.remoto))
        self.git(self.qui, "push", "-q", "origin", "main", "main:sviluppo")
        self.git(self.remoto, "symbolic-ref", "HEAD", "refs/heads/riposo")  # git non rifiuta di cancellare main
        subprocess.run(["sh", "tools/install_git_hooks.sh"], cwd=self.qui, capture_output=True, text=True, check=True,
                       timeout=60, env=self.env)
        self.sviluppo = self.git(self.remoto, "rev-parse", "sviluppo").stdout.strip()
        # una storia diversa: per mandarla su sviluppo bisogna forzare
        self.git(self.qui, "checkout", "-q", "--orphan", "altro")
        self.git(self.qui, "commit", "-qm", "storia diversa")

    def git(self, cwd, *argomenti):
        return subprocess.run(["git", *argomenti], cwd=cwd, capture_output=True, text=True, check=False, timeout=60,
                              env=self.env)

    def shell(self, comando):
        return subprocess.run(comando, shell=True, cwd=self.qui, capture_output=True, text=True, check=False,
                              timeout=60, env=self.env)

    def sviluppo_intatto(self):
        return self.git(self.remoto, "rev-parse", "--verify", "-q", "refs/heads/sviluppo").stdout.strip() == self.sviluppo

    def rifiutati(self, cancella, forza):
        for comando in (cancella, forza):
            with self.subTest(comando):
                uscita = self.shell(comando)
                self.assertNotEqual(uscita.returncode, 0, comando)
                self.assertIn("pre-push:", uscita.stderr, comando)
                self.assertTrue(self.sviluppo_intatto(), comando)

    def test_con_un_alias(self):
        self.git(self.qui, "config", "alias.manda", "push origin")
        self.rifiutati("git manda :sviluppo", "git manda +altro:sviluppo")

    def test_con_sh_c(self):
        self.rifiutati("sh -c 'git push origin --delete sviluppo'", "sh -c 'git push -f origin altro:sviluppo'")

    def test_con_il_nome_in_una_variabile(self):
        self.rifiutati("B=sviluppo; git push origin :$B", "B=sviluppo; git push --force origin altro:$B")

    def test_con_la_destinazione_nelle_impostazioni(self):
        self.rifiutati("git config remote.origin.push :sviluppo && git push origin",
                       "git config remote.origin.push +altro:sviluppo && git push origin")

    def test_due_rami_protetti_insieme_rifiutati(self):
        self.git(self.qui, "checkout", "-q", "main")
        self.git(self.qui, "commit", "-q", "--allow-empty", "-m", "due")
        uscita = self.git(self.qui, "push", "origin", "main:main", "main:sviluppo")
        self.assertNotEqual(uscita.returncode, 0)
        self.assertIn("più di un ramo protetto", uscita.stderr)
        self.assertTrue(self.sviluppo_intatto())

    def test_un_ramo_protetto_e_uno_di_lavoro_passano(self):
        self.git(self.qui, "checkout", "-q", "main")
        self.git(self.qui, "commit", "-q", "--allow-empty", "-m", "due")
        uscita = self.git(self.qui, "push", "origin", "main:sviluppo", "main:ai/lavoro")
        self.assertEqual(uscita.returncode, 0, uscita.stderr)

    def test_l_invio_in_avanti_di_land_passa(self):
        """Lo stesso comando di tools/session_sync.sh land: `git -C "$wt" push --quiet origin HEAD:$BASE`."""
        self.git(self.qui, "checkout", "-q", "main")
        self.git(self.qui, "commit", "-q", "--allow-empty", "-m", "due")
        uscita = self.git(self.qui, "push", "--quiet", "origin", "HEAD:sviluppo")
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        self.assertEqual(self.git(self.remoto, "rev-parse", "sviluppo").stdout, self.git(self.qui, "rev-parse", "HEAD").stdout)


if __name__ == "__main__":
    unittest.main()
