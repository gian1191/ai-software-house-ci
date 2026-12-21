import unittest
import subprocess
import tempfile
from pathlib import Path
from tools.file_nuovo_sessione import creato_dalla_sessione


class FileNuovoSessioneTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        # git init
        subprocess.run(["git", "init"], cwd=self.repo, check=True)
        # config user
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@test"], cwd=self.repo, check=True)
        # crea tools/vecchio.py e commit iniziale
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "vecchio.py").write_text("# vecchio\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.repo, check=True)
        # imposta origin/main
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.repo, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_nuovo_non_in_base_da_true(self):
        # tools/nuovo.py non esiste nella base della sessione
        self.assertTrue(creato_dalla_sessione(self.repo, "tools/nuovo.py", base="origin/main"))

    def test_file_esistente_in_base_da_false(self):
        # tools/vecchio.py esiste nella base della sessione
        self.assertFalse(creato_dalla_sessione(self.repo, "tools/vecchio.py", base="origin/main"))

    def test_senza_base_da_false(self):
        # B99: senza la base vera non si indovina origin/main: si rifiuta
        self.assertFalse(creato_dalla_sessione(self.repo, "tools/nuovo.py"))

    def test_base_inesistente_da_false(self):
        # base che non esiste -> comando fallisce -> False
        self.assertFalse(creato_dalla_sessione(self.repo, "tools/qualsiasi.py", base="non-esiste"))


if __name__ == "__main__":
    unittest.main()
