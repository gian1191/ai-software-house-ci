"""Ordine K08: il lucchetto del Mac (tools/git-hooks/pre-push) protegge `main` e anche `sviluppo`.

Un push forzato o una cancellazione di uno dei due rami viene rifiutato; un push normale su un ramo di lavoro passa.
Si prova con un deposito finto e un remoto finto, con il pre-push vero acceso come fa tools/install_git_hooks.sh.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]


def git(cwd, *argomenti, controlla=True):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *argomenti], cwd=cwd,
                          capture_output=True, text=True, check=controlla, timeout=60)


class PrePushSviluppo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.remoto, self.qui = base / "remoto.git", base / "qui"
        git(base, "init", "-q", "--bare", "-b", "main", str(self.remoto))
        git(base, "init", "-q", "-b", "main", str(self.qui))
        (self.qui / "tools" / "git-hooks").mkdir(parents=True)
        shutil.copy(RADICE / "tools" / "git-hooks" / "pre-push", self.qui / "tools" / "git-hooks" / "pre-push")
        shutil.copy(RADICE / "tools" / "install_git_hooks.sh", self.qui / "tools" / "install_git_hooks.sh")
        git(self.qui, "add", "-A")
        git(self.qui, "commit", "-qm", "uno")
        git(self.qui, "remote", "add", "origin", str(self.remoto))
        git(self.qui, "push", "-q", "origin", "main", "main:sviluppo")
        uscita = subprocess.run(["sh", "tools/install_git_hooks.sh"], cwd=self.qui, capture_output=True, text=True,
                                check=True, timeout=60)
        self.assertIn("sviluppo", uscita.stdout)
        # un commit che riscrive la storia: non discende da quello già sul remoto
        git(self.qui, "checkout", "-q", "--orphan", "altro")
        git(self.qui, "commit", "-qm", "storia diversa")

    def test_push_forzato_su_sviluppo_rifiutato(self):
        uscita = git(self.qui, "push", "-f", "origin", "altro:sviluppo", controlla=False)
        self.assertNotEqual(uscita.returncode, 0)
        self.assertIn("force push su sviluppo non permesso", uscita.stderr)

    def test_push_forzato_su_main_rifiutato(self):
        uscita = git(self.qui, "push", "-f", "origin", "altro:main", controlla=False)
        self.assertNotEqual(uscita.returncode, 0)
        self.assertIn("force push su main non permesso", uscita.stderr)

    def test_cancellare_sviluppo_rifiutato(self):
        uscita = git(self.qui, "push", "origin", ":sviluppo", controlla=False)
        self.assertNotEqual(uscita.returncode, 0)
        self.assertIn("cancellare sviluppo non è permesso", uscita.stderr)

    def test_push_normale_su_ramo_di_lavoro_passa(self):
        uscita = git(self.qui, "push", "-f", "origin", "altro:ai/lavoro", controlla=False)
        self.assertEqual(uscita.returncode, 0, uscita.stderr)

    def test_avanti_veloce_su_sviluppo_passa(self):
        git(self.qui, "checkout", "-q", "main")
        git(self.qui, "commit", "-q", "--allow-empty", "-m", "due")
        uscita = git(self.qui, "push", "origin", "main:sviluppo", controlla=False)
        self.assertEqual(uscita.returncode, 0, uscita.stderr)


if __name__ == "__main__":
    unittest.main()
