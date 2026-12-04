import unittest
import tempfile
import subprocess
from unittest import mock
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.ramo_in_main import contenuto_in_main


class TestRamoInMain(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"RAMO_BASE": "main"})  # le prove non dipendono dall'interruttore runs/ramo-base.txt
        patcher.start()
        self.addCleanup(patcher.stop)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)

        # Inizializza repo git
        subprocess.run(["git", "init", "-b", "main"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@t.it"], cwd=self.repo, check=True)

        # Commit iniziale
        (self.repo / "README.md").write_text("init")
        subprocess.run(["git", "add", "README.md"], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.repo, check=True)

        # Crea refs/remotes/origin/main
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.repo, check=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_git(self, *args, check=True):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, check=check)

    def test_squash_merge_simulato_da_true(self):
        """Ramo aggiunge a.txt, main ha stesso a.txt (simula squash) -> True."""
        # Crea ramo feature
        self._run_git("checkout", "-b", "feature-a")
        (self.repo / "a.txt").write_text("contenuto uguale")
        self._run_git("add", "a.txt")
        self._run_git("commit", "-m", "aggiunge a.txt")

        # Torna a main e aggiungi lo stesso file (simula squash merge)
        self._run_git("checkout", "main")
        (self.repo / "a.txt").write_text("contenuto uguale")
        self._run_git("add", "a.txt")
        self._run_git("commit", "-m", "squash merge a.txt")
        self._run_git("update-ref", "refs/remotes/origin/main", "HEAD")

        # Torna al ramo feature
        self._run_git("checkout", "feature-a")

        self.assertTrue(contenuto_in_main(self.repo, "feature-a"))

    def test_file_nuovo_in_ramo_da_false(self):
        """Ramo aggiunge b.txt che in main non c'è -> False."""
        self._run_git("checkout", "-b", "feature-b")
        (self.repo / "b.txt").write_text("solo nel ramo")
        self._run_git("add", "b.txt")
        self._run_git("commit", "-m", "aggiunge b.txt")

        self.assertFalse(contenuto_in_main(self.repo, "feature-b"))

    def test_ramo_senza_cambiamenti_da_true(self):
        """Ramo che non cambia niente -> True."""
        self._run_git("checkout", "-b", "feature-vuoto")
        # Nessun commit aggiuntivo

        self.assertTrue(contenuto_in_main(self.repo, "feature-vuoto"))

    def test_base_inesistente_da_false(self):
        """Base inesistente -> False."""
        self._run_git("checkout", "-b", "feature-base")

        self.assertFalse(contenuto_in_main(self.repo, "feature-base", "origin/inesistente"))


if __name__ == "__main__":
    unittest.main()
