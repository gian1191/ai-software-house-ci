import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.workspace import Edit


class FileSparitoMessaggioTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmpdir.name)
        subprocess.run(["git", "init"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@test"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.repo, check=True)
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "dummy.py").write_text("# dummy\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "base"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.repo, check=True, capture_output=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_apply_edits_file_non_esistente_con_search_non_vuoto(self):
        """Tentare di modificare un file inesistente con SEARCH non vuoto solleva errore con 'PER INTERO'."""
        edit = Edit(path="tools/x.py", search="qualcosa", replace="altro")
        with self.assertRaises(ValueError) as ctx:
            workspace.apply_edits(self.repo, [edit], [])
        self.assertIn("PER INTERO", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
