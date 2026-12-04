import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import workspace


def _git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


class PrepareWorktreeRamoTest(unittest.TestCase):
    def test_cartella_sul_ramo_di_un_altra_sessione_non_si_riusa(self):
        with tempfile.TemporaryDirectory() as tmp:
            progetto = Path(tmp, "progetto")
            progetto.mkdir()
            _git(progetto, "init", "-q", "-b", "main")
            (progetto / "a.txt").write_text("uno\n")
            _git(progetto, "add", "-A")
            _git(progetto, "commit", "-qm", "init")
            mia, altra = Path(tmp, "runs/mia/worktree"), Path(tmp, "runs/altra/worktree")
            workspace.prepare_worktree(progetto, altra, "ai-house/altra", "main")
            # La cartella «mia» ha un .git che punta al registro dell'altra sessione (nome riusato).
            mia.mkdir(parents=True)
            (mia / ".git").write_text((altra / ".git").read_text())
            info = workspace.prepare_worktree(progetto, mia, "ai-house/mia", "main")
            self.assertFalse(info["reused"] and _git(mia, "branch", "--show-current") != "ai-house/mia")
            self.assertEqual(_git(mia, "branch", "--show-current"), "ai-house/mia")
            self.assertEqual(_git(altra, "branch", "--show-current"), "ai-house/altra")


if __name__ == "__main__":
    unittest.main()
