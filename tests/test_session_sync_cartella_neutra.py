"""La cartella condivisa lascia il nome main (la PR 633 restava attaccata a ogni thread) e continua ad aggiornarsi."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.hooks import main_protetto

SCRIPT = Path(__file__).parent.parent / "tools" / "session_sync.sh"
AUTORE = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def run(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True, env={**os.environ, **AUTORE, "RAMO_BASE": "main"})


class CartellaNeutra(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        origin, self.repo, self.altro = (Path(d.name) / n for n in ("origin.git", "repo", "altro"))
        run("git", "init", "-q", "--bare", "-b", "main", str(origin))
        run("git", "clone", "-q", str(origin), str(self.repo))
        self.git("checkout", "-q", "-b", "main")
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "session_sync.sh").write_text(SCRIPT.read_text())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.git("push", "-q", "-u", "origin", "main")
        run("git", "clone", "-q", str(origin), str(self.altro))

    def git(self, *a, dove=None):
        r = run("git", *a, cwd=dove or self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def pubblica(self, nome):
        (self.altro / nome).write_text(nome)
        self.git("add", "-A", dove=self.altro)
        self.git("commit", "-q", "-m", nome, dove=self.altro)
        self.git("push", "-q", "origin", "main", dove=self.altro)
        return self.git("rev-parse", "HEAD", dove=self.altro)

    def sincronizza(self):
        r = run("bash", "tools/session_sync.sh", "sync-main", cwd=self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_passa_al_ramo_neutro_e_segue_main(self):
        nuovo = self.pubblica("uno")
        self.sincronizza()
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "cartella-condivisa")
        self.assertEqual(self.git("rev-parse", "HEAD"), nuovo)
        self.assertEqual(self.git("rev-parse", "main"), nuovo)
        nuovo = self.pubblica("due")
        self.git("pull", "-q", "--ff-only")  # quello che fa la fila
        self.assertEqual(self.git("rev-parse", "HEAD"), nuovo)
        self.sincronizza()
        self.assertEqual(self.git("rev-parse", "main"), nuovo)
        self.assertEqual(workspace.local_git_branch(self.repo), "main")

    def test_altro_ramo_non_si_tocca(self):
        self.git("switch", "-q", "-c", "altro-lavoro")
        self.pubblica("uno")
        self.sincronizza()
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "altro-lavoro")

    def test_il_ramo_della_cartella_e_protetto(self):
        self.assertEqual(main_protetto.decidi("git commit -m x", "cartella-condivisa"),
                         ("blocca", main_protetto.MOTIVO_MAIN))


if __name__ == "__main__":
    unittest.main()
