"""Ordine K68 (sessione L96): all'avvio di una sessione, `session_sync.sh start` dice se il lucchetto di git è spento.

Il lucchetto (tools/git-hooks/pre-push) vale solo se `core.hooksPath` punta a `tools/git-hooks`. Lo script lo dice
con una riga e il comando per rimetterlo, ma non lo cambia da solo. La riga va sull'errore: chi legge il percorso
della cartella dall'uscita normale continua a trovarlo da solo.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "session_sync.sh"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class TestLucchettoAllAvvio(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        base = Path(self.d.name).resolve()  # sul Mac la cartella provvisoria /var è un collegamento a /private/var
        remoto, self.root = base / "remoto.git", base / "casa"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
        subprocess.run(["git", "clone", "-q", str(remoto), str(self.root)], check=True, capture_output=True)
        git(self.root, "config", "user.email", "a@b.c")
        git(self.root, "config", "user.name", "t")
        (self.root / "tools").mkdir()
        shutil.copy(SCRIPT, self.root / "tools" / "session_sync.sh")
        (self.root / ".gitignore").write_text("runs/\nwork/\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main", "HEAD:sviluppo")
        self.env = {**os.environ, "RAMO_BASE": "sviluppo"}

    def start(self, tema):
        return subprocess.run(["bash", str(self.root / "tools" / "session_sync.sh"), "start", tema], cwd=self.root,
                              capture_output=True, text=True, env=self.env, timeout=120)

    def test_lucchetto_spento_lo_dice_e_non_lo_cambia(self):
        uscita = self.start("prova")
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        self.assertIn("lucchetto di git è spento", uscita.stderr)
        self.assertIn("tools/install_git_hooks.sh", uscita.stderr)
        self.assertEqual(uscita.stdout.strip(), str(self.root / "work" / "prova"))
        cambiato = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=self.root, capture_output=True,
                                  text=True, check=False)
        self.assertEqual(cambiato.stdout.strip(), "")

    def test_lucchetto_altrove_lo_dice(self):
        git(self.root, "config", "core.hooksPath", "/dev/null")
        uscita = self.start("prova")
        self.assertIn("lucchetto di git è spento", uscita.stderr)
        self.assertEqual(git(self.root, "config", "--get", "core.hooksPath"), "/dev/null")

    def test_lucchetto_acceso_niente_riga(self):
        git(self.root, "config", "core.hooksPath", "tools/git-hooks")
        uscita = self.start("prova")
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        self.assertNotIn("lucchetto", uscita.stderr)

    def test_cartella_gia_pronta_lo_dice_lo_stesso(self):
        self.start("prova")
        uscita = self.start("prova")
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        self.assertIn("lucchetto di git è spento", uscita.stderr)
        self.assertEqual(uscita.stdout.strip(), str(self.root / "work" / "prova"))


if __name__ == "__main__":
    unittest.main()
