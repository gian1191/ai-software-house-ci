import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "session_sync.sh"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class TestRamoBase(unittest.TestCase):
    """Prova in un repository finto: con RAMO_BASE=sviluppo si pubblica su sviluppo e main non si muove."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        base = Path(self.d.name)
        self.remoto = base / "remoto.git"
        self.root = base / "casa"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remoto)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.root)], check=True, capture_output=True)
        git(self.root, "config", "user.email", "a@b.c")
        git(self.root, "config", "user.name", "t")
        (self.root / "tools").mkdir()
        shutil.copy(SCRIPT, self.root / "tools" / "session_sync.sh")
        (self.root / "tools" / "__init__.py").write_text("")  # K04: il land prende tools/ dalla base
        shutil.copy(SCRIPT.parent / "verde_pubblico_prova.py", self.root / "tools")  # K07: il land chiede il verde
        (self.root / "file.txt").write_text("uno\n")
        (self.root / "runs").mkdir()
        # K07: i comandi finti (CHECK_CMD=true ecc.) valgono solo con il foglio di emergenza recente
        (self.root / "runs" / "cotti-ordini").mkdir()
        (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("prova\n")
        (self.root / ".gitignore").write_text("runs/\nwork/\n__pycache__/\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        git(self.root, "push", "-q", "origin", "HEAD:sviluppo")
        self.env = {**senza_claude(), "DOC_CMD": "true", "CHECK_CMD": "true", "TEST_CMD": "true", "RAMO_BASE": "sviluppo"}

    def tearDown(self):
        self.d.cleanup()

    def sync(self, *args):
        return subprocess.run(["bash", str(self.root / "tools" / "session_sync.sh"), *args],
                              cwd=self.root, capture_output=True, text=True, env=self.env)

    def test_land_su_sviluppo_non_tocca_main(self):
        main_prima = git(self.remoto, "rev-parse", "main")
        r = self.sync("start", "prova")
        self.assertEqual(r.returncode, 0, r.stderr)
        wt = self.root / "work" / "prova"
        (wt / "file.txt").write_text("due\n")
        git(wt, "commit", "-qam", "modifica")
        r = self.sync("land", "prova")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("origin/sviluppo", r.stdout)
        self.assertEqual(git(self.remoto, "rev-parse", "main"), main_prima)
        self.assertNotEqual(git(self.remoto, "rev-parse", "sviluppo"), main_prima)
        self.assertEqual(self.sync("finish", "prova").returncode, 0)

    def test_interruttore_su_file_e_ritorno_a_main(self):
        self.env.pop("RAMO_BASE")
        (self.root / "runs" / "ramo-base.txt").write_text("sviluppo\n")
        main_prima = git(self.remoto, "rev-parse", "main")
        self.assertEqual(self.sync("start", "prova").returncode, 0)
        wt = self.root / "work" / "prova"
        (wt / "file.txt").write_text("quattro\n")
        git(wt, "commit", "-qam", "modifica")
        r = self.sync("land", "prova")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(git(self.remoto, "rev-parse", "main"), main_prima)
        self.assertNotEqual(git(self.remoto, "rev-parse", "sviluppo"), main_prima)
        self.sync("finish", "prova")
        # ritorno indietro: basta cancellare il file, e lo script torna su main
        (self.root / "runs" / "ramo-base.txt").unlink()
        self.assertIn("origin/main", self.sync("status").stdout)

    def test_senza_ramo_base_si_pubblica_su_main(self):
        self.env.pop("RAMO_BASE")
        self.sync("start", "prova")
        wt = self.root / "work" / "prova"
        (wt / "file.txt").write_text("tre\n")
        git(wt, "commit", "-qam", "modifica")
        sviluppo_prima = git(self.remoto, "rev-parse", "sviluppo")
        env = {**self.env, "SONAR_SU_SVILUPPO": "0"}
        self.env = env
        # su main land chiama anche Sonar, che qui non c'è: ci interessa solo dove arriva il push
        self.sync("land", "prova")
        self.assertEqual(git(self.remoto, "rev-parse", "sviluppo"), sviluppo_prima)
        self.assertNotEqual(git(self.remoto, "rev-parse", "main"), sviluppo_prima)
