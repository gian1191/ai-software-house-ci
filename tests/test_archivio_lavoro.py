import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import archivio_lavoro as al, workspace

N = "Casa-1"
RAMO = "ai-house/Casa-1"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True).stdout.strip()


def rotto(comando):
    vero = workspace.lancia_git

    def lancia(cartella, *args, **kw):
        if comando in args:
            return subprocess.CompletedProcess(args, 1, "", "rotto")
        return vero(cartella, *args, **kw)
    return mock.patch.object(workspace, "lancia_git", lancia)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name).resolve()
        git(self.cwd, "init", "-q", "-b", "main")
        git(self.cwd, "config", "user.email", "a@b.c")
        git(self.cwd, "config", "user.name", "a")
        (self.cwd / ".gitignore").write_text("runs/\n")
        git(self.cwd, "add", ".")
        git(self.cwd, "commit", "-qm", "base")
        self.lavoro = self.cwd / "runs" / N / "worktree"
        git(self.cwd, "worktree", "add", "-q", "-b", RAMO, str(self.lavoro), "main")
        self.sha = git(self.cwd, "rev-parse", RAMO)


class StaccaTest(Base):
    def test_modifiche_sul_ramo_e_cartella_messa_da_parte(self):
        (self.lavoro / "nuovo.txt").write_text("non salvato")
        (self.lavoro / ".env").write_text("segreto")
        self.assertEqual(al.stacca(self.cwd, N), "")
        self.assertEqual(git(self.cwd, "show", f"{RAMO}:nuovo.txt"), "non salvato")
        self.assertNotIn(".env", git(self.cwd, "ls-tree", "--name-only", RAMO).split())
        messa = self.lavoro.with_name(al.STACCATA)
        self.assertTrue((messa / "nuovo.txt").is_file())
        self.assertTrue((messa / ".git-staccato").is_file())
        self.assertEqual(al.stacca(self.cwd, N), "")

    def test_senza_modifiche_il_ramo_non_cambia(self):
        self.assertEqual(al.stacca(self.cwd, N), "")
        self.assertEqual(git(self.cwd, "rev-parse", RAMO), self.sha)

    def test_commit_su_un_altro_ramo_resta_raggiungibile(self):
        git(self.lavoro, "checkout", "-q", "-b", "altro")
        (self.lavoro / "x.txt").write_text("x")
        git(self.lavoro, "add", ".")
        git(self.lavoro, "commit", "-qm", "x")
        testa = git(self.lavoro, "rev-parse", "HEAD")
        self.assertEqual(al.stacca(self.cwd, N), "")
        git(self.cwd, "merge-base", "--is-ancestor", testa, RAMO)

    def test_collegamento_preso_da_altri(self):
        (self.lavoro / ".git").write_text("gitdir: /non/esiste\n")
        self.assertFalse(al.collegamento_suo(self.lavoro))
        (self.lavoro / "y.txt").write_text("y")
        self.assertEqual(al.stacca(self.cwd, N), "")
        self.assertEqual(git(self.cwd, "show", f"{RAMO}:y.txt"), "y")

    def test_se_qualcosa_fallisce_non_stacca(self):
        (self.lavoro / "z.txt").write_text("z")
        for comando in ("--git-common-dir", "add", "commit-tree", "update-ref", "--verify"):
            with rotto(comando):
                self.assertTrue(al.stacca(self.cwd, N), comando)
            self.assertTrue(self.lavoro.is_dir())
        self.lavoro.with_name(al.STACCATA).mkdir()
        self.assertIn("staccata", al.stacca(self.cwd, N))

    def test_repository_annidato(self):
        dentro = self.lavoro / "dentro"
        dentro.mkdir()
        git(dentro, "init", "-q")
        git(dentro, "-c", "user.email=a@b.c", "-c", "user.name=a", "commit", "-qm", "x", "--allow-empty")
        self.assertIn("altro repository", al.stacca(self.cwd, N))


class InTestaTest(Base):
    def test_il_gruppo_va_dopo_le_rilavorazioni(self):
        fila = self.cwd / "fila.txt"
        fila.write_text("# titolo\nrilavora-pr-1.txt\na.txt\ng/1-x.txt\n# g/2-y.txt (IN ATTESA: dopo g/1-x.txt in main)\n")
        self.assertEqual(al.in_testa(fila, "g"), 2)
        self.assertEqual(fila.read_text().splitlines()[1:], ["rilavora-pr-1.txt", "g/1-x.txt",
                         "# g/2-y.txt (IN ATTESA: dopo g/1-x.txt in main)", "a.txt"])
        self.assertEqual(al.in_testa(fila, "manca"), 0)
        self.assertEqual(al.in_testa(self.cwd / "non-esiste", "g"), 0)


if __name__ == "__main__":
    unittest.main()
