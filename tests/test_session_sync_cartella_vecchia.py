"""session_sync.sh start: una cartella work/ vecchia e non registrata in git non va riusata."""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "tools" / "session_sync.sh"


def run(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True)


class TestCartellaVecchia(unittest.TestCase):
    def test_start_sposta_la_cartella_non_valida(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            origin, repo = d / "origin.git", d / "repo"
            run("git", "init", "-q", "--bare", "-b", "main", str(origin))
            run("git", "clone", "-q", str(origin), str(repo))
            run("git", "-C", str(repo), "checkout", "-q", "-b", "main")
            (repo / "tools").mkdir()
            (repo / "tools" / "session_sync.sh").write_text(SCRIPT.read_text())
            run("git", "-C", str(repo), "add", "-A")
            run("git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                "commit", "-q", "-m", "x")
            run("git", "-C", str(repo), "push", "-q", "origin", "main")
            vecchia = repo / "work" / "pr-1"
            vecchia.mkdir(parents=True)
            (vecchia / ".git").write_text("gitdir: /non/esiste\n")
            r = run("bash", "tools/session_sync.sh", "start", "pr-1", cwd=repo)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(run("git", "-C", str(vecchia), "rev-parse", "--git-dir").returncode == 0)
            self.assertTrue(list((repo / "work").glob("pr-1.vecchia-*")))


if __name__ == "__main__":
    unittest.main()
