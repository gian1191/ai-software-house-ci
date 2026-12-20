"""session_sync.sh: i casi rari (blocchi, lock, push rifiutato, skill, stato) in un repository finto."""
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "session_sync.sh"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class TestSessionSyncScenari(unittest.TestCase):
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
        (self.root / "tools" / "sync_skills_globali.py").write_text('print("skill sincronizzate")\n', encoding="utf-8")
        (self.root / "skills").mkdir()
        (self.root / "skills" / "a.txt").write_text("x\n", encoding="utf-8")
        (self.root / "file.txt").write_text("uno\n")
        (self.root / "runs").mkdir()
        # K07: i comandi finti (CHECK_CMD=true ecc.) valgono solo con il foglio di emergenza recente
        (self.root / "runs" / "cotti-ordini").mkdir()
        (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("prova\n")
        (self.root / ".gitignore").write_text("runs/\nwork/\n__pycache__/\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        self.env = {**senza_claude(), "DOC_CMD": "true", "CHECK_CMD": "true", "TEST_CMD": "true", "REGOLE_CMD": "true", "HOME": self.d.name}
        self.env.pop("RAMO_BASE", None)

    def tearDown(self):
        self.d.cleanup()

    def sync(self, *args, env=None):
        return subprocess.run(["bash", str(self.root / "tools" / "session_sync.sh"), *args], cwd=self.root,
                              capture_output=True, text=True, env=env or self.env, check=False)

    def _tema(self, nome="t1", contenuto="due\n"):
        self.assertEqual(self.sync("start", nome).returncode, 0)
        wt = self.root / "work" / nome
        (wt / "file.txt").write_text(contenuto)
        git(wt, "commit", "-qam", "modifica")
        return wt

    def test_tema_non_valido_e_comando_sconosciuto(self):
        r = self.sync("land", "../x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("tema non valido", r.stderr)
        r = self.sync("boh")
        self.assertEqual(r.returncode, 2)

    def test_sonar_peggiorato_blocca_il_land(self):
        self._tema()
        (self.root / "runs" / "sonar-blocco.txt").write_text("motivo\n")
        r = self.sync("land", "t1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Sonar è peggiorato", r.stderr)

    def test_prove_di_regola_e_skill_globali(self):
        # K04: le prove di regola girano se ci sono nella base (copia fidata), non nel lavoro
        (self.root / "tools" / "prove_di_regola.py").write_text("")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "regola")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        self._tema()
        r = self.sync("land", "t1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Prove di regola ...", r.stdout)
        self.assertIn("skill sincronizzate", r.stdout)

    def test_cartella_condivisa_con_modifiche_non_si_tocca_e_ramo_neutro_esistente(self):
        self._tema()
        (self.root / "file.txt").write_text("modifica a mano\n")
        r = self.sync("land", "t1")
        self.assertIn("modifiche non committate", r.stdout)
        git(self.root, "checkout", "-q", "--", "file.txt")
        (self.root / "runs" / "sonar-blocco.txt").unlink(missing_ok=True)
        wt = self._tema("t2", "tre\n")
        git(self.root, "branch", "cartella-condivisa")
        r = self.sync("land", "t2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("allineata a origin/main", r.stdout)

    def test_push_rifiutato_piu_volte(self):
        self._tema()
        hook = self.remoto / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        r = self.sync("land", "t1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("push rifiutato più volte", r.stderr)

    def test_lock_vecchio_e_lock_in_attesa(self):
        self._tema()
        lock = self.root / ".git" / "session-sync.lock"
        lock.mkdir()
        (lock / "pid").write_text("99999999\n")
        self.assertEqual(self.sync("sync-main").returncode, 0)
        attesa = subprocess.Popen(["sleep", "30"])
        self.addCleanup(attesa.kill)
        lock.mkdir()
        (lock / "pid").write_text(f"{attesa.pid}\n")
        (lock / "chi").write_text("altro-tema\n")
        threading.Timer(1.0, lambda: (attesa.kill(), attesa.wait())).start()
        r = self.sync("sync-main")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Aspetto che finisca il land di altro-tema", r.stdout)

    def test_land_con_lo_script_del_worktree_non_parte(self):
        """G16: lo script che sta nel lavoro non pubblica: esce con 2, dice il comando giusto, non tocca il lucchetto."""
        wt = self._tema()
        altro = subprocess.Popen(["sleep", "30"])
        self.addCleanup(altro.kill)
        lock = self.root / ".git" / "session-sync.lock"
        lock.mkdir()
        (lock / "pid").write_text(f"{altro.pid}\n")
        (lock / "chi").write_text("altro-tema\n")
        r = subprocess.run(["bash", str(wt / "tools" / "session_sync.sh"), "land", "t1"], cwd=wt, capture_output=True,
                           text=True, env=self.env, timeout=30, check=False)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("la pubblicazione si lancia dalla cartella della casa:", r.stderr)
        self.assertIn("tools/session_sync.sh land t1", r.stderr)
        self.assertNotIn("Aspetto", r.stdout)
        self.assertEqual((lock / "pid").read_text(), f"{altro.pid}\n")  # il lucchetto dell'altro resta com'era
        self.assertEqual(git(self.remoto, "rev-parse", "main"), git(self.root, "rev-parse", "origin/main"))

    def test_land_con_lo_script_della_casa_dalla_cartella_del_lavoro_funziona(self):
        """G16: lo script della casa pubblica anche se lo si lancia stando nel worktree (come land_automatico)."""
        wt = self._tema()
        r = subprocess.run(["bash", str(self.root / "tools" / "session_sync.sh"), "land", "t1"], cwd=wt,
                           capture_output=True, text=True, env=self.env, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(git(self.remoto, "rev-parse", "main"), git(wt, "rev-parse", "HEAD"))

    def test_start_scrive_il_registro_del_tema_e_controlla_le_sovrapposizioni(self):
        """Con registro_temi e sovrapposizioni nel repo, «start» li lancia con tema e file dichiarati (riga del registro)."""
        (self.root / "tools" / "registro_temi.py").write_text(
            "import sys\nfrom pathlib import Path\nPath('registrato.txt').write_text(' '.join(sys.argv[1:]))\n", encoding="utf-8")
        (self.root / "tools" / "sovrapposizioni.py").write_text(
            "import sys\nfrom pathlib import Path\nPath('controllato.txt').write_text(' '.join(sys.argv[1:]))\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "registro finto")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        r = self.sync("start", "t9", "a.py", "b.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        wt = self.root / "work" / "t9"
        self.assertEqual((wt / "registrato.txt").read_text(encoding="utf-8"), "scrivi t9 a.py b.py")
        self.assertIn("--tema t9", (wt / "controllato.txt").read_text(encoding="utf-8"))

    def test_stato_con_un_tema_e_sync_skills(self):
        self._tema()
        r = self.sync("status")
        self.assertIn("tema t1:", r.stdout)
        self.assertIn("1 avanti", r.stdout)
        r = self.sync("sync-skills")
        self.assertIn("skill sincronizzate", r.stdout)

    def test_skill_solo_da_main_con_il_programma_della_casa(self):
        # K05: con la base su sviluppo le skill vengono da origin/main e il programma è quello della cartella condivisa
        (self.root / "tools" / "sync_skills_globali.py").write_text(
            'import sys; print("programma della casa:", open(sys.argv[2] + "/a.txt").read().strip())\n',
            encoding="utf-8")
        git(self.root, "commit", "-qam", "programma della casa")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        git(self.root, "switch", "-q", "-c", "lavoro")
        (self.root / "tools" / "sync_skills_globali.py").write_text('print("programma del lavoro")\n', encoding="utf-8")
        (self.root / "skills" / "a.txt").write_text("regola del lavoro\n", encoding="utf-8")
        git(self.root, "commit", "-qam", "lavoro non promosso")
        git(self.root, "push", "-q", "origin", "HEAD:sviluppo")
        git(self.root, "switch", "-q", "main")
        r = self.sync("sync-skills", env={**self.env, "RAMO_BASE": "sviluppo"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("programma della casa: x", r.stdout)
        self.assertNotIn("del lavoro", r.stdout)

    def test_skill_non_sincronizzabili_non_bloccano(self):
        (self.root / "tools" / "sync_skills_globali.py").write_text("import sys; sys.exit(3)\n")
        git(self.root, "commit", "-qam", "skill rotte")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        r = self.sync("sync-skills")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("non riuscita", r.stdout)


if __name__ == "__main__":
    unittest.main()
