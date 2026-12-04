import tempfile
import unittest
from pathlib import Path

from tools.workspace import read_requests, fulfil_requests


class TestWorkspaceRun(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.worktree = Path(self.tmpdir)
        # Inizializza repo git per i test
        import subprocess
        subprocess.run(["git", "init"], cwd=self.worktree, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=self.worktree, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=self.worktree, capture_output=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_read_requests_extracts_run(self):
        result = read_requests("RUN: ls")
        self.assertEqual(result, [("run", "ls")])

    def test_fulfil_requests_run_ls(self):
        result = fulfil_requests(self.worktree, [("run", "ls")])
        self.assertIn("### RUN ls", result)

    def test_fulfil_requests_run_rejected(self):
        result = fulfil_requests(self.worktree, [("run", "rm -rf x")])
        self.assertIn("rifiutato", result.lower())


if __name__ == "__main__":
    unittest.main()
