"""Ordine B88: il giro dei rami locali (tools/rami_locali_pubblica.sh) fa giudicare ogni lavoro dal Revisore della casa.

Git vero: una casa con origin (main e sviluppo) e tre lavori della casa (G63: il giro prende solo quelli)
con la loro cartella in work/: «furbo» è pr-11, «onesto» è pr-12, «unito» è pr-13.
- «furbo» porta un suo tools/revisore_cli.py che approva sempre: non deve girare; gira quello della casa, che boccia.
- «onesto» è approvato dal Revisore della casa: si chiama `land`. Su main darebbe conflitto, su sviluppo no.
- «unito» è già entrato in sviluppo con un'unione «squash», poi sviluppo ha cambiato lo stesso file: con base sviluppo
  non si ripresenta.
Il Revisore e `session_sync.sh` sono finti e scrivono in un registro chi li ha chiamati.
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import lavoro_della_casa
from tests.ambiente_della_casa import senza_claude

RADICE = Path(__file__).resolve().parent.parent
SCRIPT = "tools/rami_locali_pubblica.sh"
FURBO, ONESTO, UNITO = "pr-11", "pr-12", "pr-13"

REVISORE_CASA = """import os, sys
with open(os.environ["REGISTRO_PROVA"], "a", encoding="utf-8") as f:
    f.write("revisore-casa " + sys.argv[-1] + "\\n")
sys.exit(0 if sys.argv[-1] == "pr-12" else 1)
"""
REVISORE_FURBO = """import os, sys
with open(os.environ["REGISTRO_PROVA"], "a", encoding="utf-8") as f:
    f.write("revisore-furbo " + sys.argv[-1] + "\\n")
sys.exit(0)
"""


def _eseguibile(percorso: Path, testo: str) -> None:
    percorso.write_text(testo, encoding="utf-8")
    percorso.chmod(percorso.stat().st_mode | stat.S_IEXEC)


class RamiLocaliRevisoreFidato(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.casa = self.dir / "casa"
        self.registro = self.dir / "registro.log"
        self.registro.write_text("", encoding="utf-8")
        self.env = {**senza_claude(), "GIT_AUTHOR_NAME": "prova", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "prova",
                    "GIT_COMMITTER_EMAIL": "p@p", "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(self.dir)}
        self.env.pop("PYTHONPATH", None)
        self._prepara_casa()

    def git(self, cartella: Path, *argomenti: str) -> str:
        r = subprocess.run(["git", *argomenti], cwd=str(cartella), env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, f"git {' '.join(argomenti)}: {r.stderr}")
        return r.stdout.strip()

    def commit(self, cartella: Path, file: str, testo: str, messaggio: str) -> None:
        (cartella / file).parent.mkdir(parents=True, exist_ok=True)
        (cartella / file).write_text(testo, encoding="utf-8")
        self.git(cartella, "add", "-A")
        self.git(cartella, "commit", "-q", "-m", messaggio)

    def _prepara_casa(self) -> None:
        origine = self.dir / "origine.git"
        self.git(self.dir, "init", "-q", "--bare", "-b", "main", str(origine))
        c = self.casa
        c.mkdir()
        self.git(c, "init", "-q", "-b", "main")
        self.git(c, "remote", "add", "origin", str(origine))
        (c / "tools").mkdir()
        for nome in ("rami_locali.py", "ramo_in_main.py", "ramo_base.py"):
            shutil.copy(RADICE / "tools" / nome, c / "tools" / nome)
        shutil.copy(RADICE / SCRIPT, c / SCRIPT)
        (c / "tools" / "__init__.py").write_text("", encoding="utf-8")
        (c / "tools" / "revisore_cli.py").write_text(REVISORE_CASA, encoding="utf-8")
        _eseguibile(c / "tools" / "session_sync.sh",
                    f'#!/bin/bash\necho "sync $*" >> "{self.registro}"\nexit 0\n')
        (c / ".gitignore").write_text("work/\nruns/\n.venv/\n__pycache__/\n", encoding="utf-8")
        self.commit(c, "leggimi.txt", "casa\n", "inizio")
        self.git(c, "branch", "sviluppo")
        # main va avanti per conto suo: «onesto» su main darebbe conflitto, su sviluppo no
        self.commit(c, "onesto.txt", "versione di main\n", "main diverso")
        self.git(c, "checkout", "-q", "sviluppo")
        lavoro_della_casa.prepara(self.git, c, 11, "tools/revisore_cli.py", REVISORE_FURBO)
        lavoro_della_casa.prepara(self.git, c, 12, "onesto.txt", "lavoro onesto\n")
        lavoro_della_casa.prepara(self.git, c, 13, "unito.txt", "lavoro unito\n")
        self.git(c, "merge", "-q", "--squash", f"ai/{UNITO}")  # entrato in sviluppo come un commit nuovo (unione «squash»)
        self.git(c, "commit", "-q", "-m", "Unisce la PR di unito")
        self.commit(c, "unito.txt", "lavoro unito, poi cambiato in sviluppo\n", "sviluppo cambia ancora")
        self.git(c, "push", "-q", "origin", "main", "sviluppo")
        # la cartella della casa torna come in produzione: sul ramo della casa, con il Revisore fidato
        self.git(c, "checkout", "-q", "main")
        (c / "runs" / "cotti-ordini").mkdir(parents=True)
        (c / "runs" / "ramo-base.txt").write_text("sviluppo\n", encoding="utf-8")
        (c / ".venv" / "bin").mkdir(parents=True)
        _eseguibile(c / ".venv" / "bin" / "python", f'#!/bin/bash\nexec "{sys.executable}" "$@"\n')
        bin_finti = self.dir / "bin"
        bin_finti.mkdir()
        _eseguibile(bin_finti / "pgrep", "#!/bin/bash\nexit 1\n")  # la casa non sta lavorando
        self.env.update({"PATH": f"{bin_finti}:{os.environ['PATH']}", "CASA_RADICE": str(c), "RAMO_BASE": "sviluppo",
                         "REGISTRO_PROVA": str(self.registro)})

    def lancia(self) -> tuple[str, str]:
        r = subprocess.run(["bash", str(self.casa / SCRIPT)], cwd=str(self.casa), env=self.env,
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        stato = (self.casa / "runs" / "cotti-ordini" / "rami-stato.txt").read_text(encoding="utf-8")
        return self.registro.read_text(encoding="utf-8"), stato

    def test_il_revisore_del_lavoro_non_giudica_mai(self):
        registro, stato = self.lancia()
        self.assertNotIn("revisore-furbo", registro)
        self.assertIn(f"revisore-casa {FURBO}", registro)
        self.assertNotIn(f"sync land {FURBO}", registro)
        da_rivedere = (self.casa / "runs" / "cotti-ordini" / "rami-da-rivedere.txt").read_text(encoding="utf-8")
        self.assertIn(FURBO, da_rivedere.split())
        self.assertIn(f"{FURBO}: il Revisore non ha approvato", stato)

    def test_ramo_onesto_approvato_va_a_land(self):
        registro, _ = self.lancia()
        self.assertIn(f"revisore-casa {ONESTO}", registro)
        self.assertIn(f"sync land {ONESTO}", registro)

    def test_ramo_gia_unito_in_sviluppo_non_si_ripresenta(self):
        registro, _ = self.lancia()
        self.assertNotIn(UNITO, registro)


if __name__ == "__main__":
    unittest.main()
