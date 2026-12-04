import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.workspace import Edit


class RiscriviFileNuovoTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmpdir.name)
        subprocess.run(["git", "init"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@test"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.repo, check=True)
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "vecchio.py").write_text("\n".join(f"print('vecchio {i}')" for i in range(10)) + "\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "base"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.repo, check=True, capture_output=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_file_nuovo_si_riscrive_con_search_vuoto(self):
        """Un file creato dalla sessione può essere riscritto per intero con SEARCH vuoto."""
        # Prima scrittura: file nuovo
        edit1 = Edit(path="tools/nuovo.py", search="", replace="prima versione\n" * 6)
        workspace.apply_edits(self.repo, [edit1], [])
        content1 = (self.repo / "tools" / "nuovo.py").read_text()
        self.assertIn("prima versione", content1)

        # Seconda scrittura: stesso file, testo diverso, SEARCH vuoto
        edit2 = Edit(path="tools/nuovo.py", search="", replace="seconda versione\n" * 6)
        workspace.apply_edits(self.repo, [edit2], [])  # non deve sollevare
        content2 = (self.repo / "tools" / "nuovo.py").read_text()
        self.assertIn("seconda versione", content2)
        self.assertNotIn("prima versione", content2)

    def test_file_gia_in_base_non_si_riscrive_con_search_vuoto(self):
        """Un file presente nella base (origin/main) non può essere riscritto con SEARCH vuoto."""
        edit = Edit(path="tools/vecchio.py", search="", replace="nuovo contenuto\n" * 6)
        with self.assertRaises(ValueError) as ctx:
            workspace.apply_edits(self.repo, [edit], [])
        self.assertIn("esiste già", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
