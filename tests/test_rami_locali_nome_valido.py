"""Ordine G26: un ramo locale con un nome che comincia con il trattino non salta il Revisore.

Git vero: una casa con origin (main e sviluppo) e tre rami con lavoro e cartella in work/:
- `ai/--help` e `ai/-x`: il nome comincia con «-», il Revisore lo prenderebbe per un'istruzione.
  Non si chiama né il Revisore né `land`: finiscono in rami-da-rivedere.txt con il motivo.
- `ai/pr-14`: un lavoro della casa (G63), passa come prima (Revisore, poi `land`).
Il Revisore finto approva tutto (come `--help`, che esce con 0) e lascia un segno nel registro.
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import lavoro_della_casa
from tests.ambiente_della_casa import senza_claude
from tools import rami_locali

RADICE = Path(__file__).resolve().parent.parent
SCRIPT = "tools/rami_locali_pubblica.sh"

REVISORE_CASA = """import os, sys
with open(os.environ["REGISTRO_PROVA"], "a", encoding="utf-8") as f:
    f.write("revisore " + " ".join(sys.argv[1:]) + "\\n")
sys.exit(0)
"""
STRANI = ("--help", "-x")


def _eseguibile(percorso: Path, testo: str) -> None:
    percorso.write_text(testo, encoding="utf-8")
    percorso.chmod(percorso.stat().st_mode | stat.S_IEXEC)


class TemaDaRamo(unittest.TestCase):
    def test_nomi_con_il_trattino_o_strani_non_sono_temi(self):
        for ramo in ("ai/--help", "ai/-x", "ai/", "ai/.nascosto", "ai/_sotto", "ai/a b", "ai/a/b"):
            self.assertEqual(rami_locali.tema_da_ramo(ramo), "", ramo)

    def test_nomi_normali_restano_temi(self):
        for tema in ("pr-207", "l226-lavoro", "A1.b_c-d", "9"):
            self.assertEqual(rami_locali.tema_da_ramo("ai/" + tema), tema)


class RamiLocaliNomeValido(unittest.TestCase):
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

    def commit(self, cartella: Path, file: str, testo: str) -> None:
        (cartella / file).write_text(testo, encoding="utf-8")
        self.git(cartella, "add", "-A")
        self.git(cartella, "commit", "-q", "-m", "lavoro")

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
        _eseguibile(c / "tools" / "session_sync.sh", f'#!/bin/bash\necho "sync $*" >> "{self.registro}"\nexit 0\n')
        (c / ".gitignore").write_text("work/\nruns/\n.venv/\n__pycache__/\n", encoding="utf-8")
        self.commit(c, "leggimi.txt", "casa\n")
        self.git(c, "branch", "sviluppo")
        for i, tema in enumerate(STRANI):
            cartella = c / "work" / tema
            self.git(c, "worktree", "add", "-q", "-b", f"ai/{tema}", str(cartella), "sviluppo")
            self.commit(cartella, f"lavoro{i}.txt", f"lavoro {i}\n")
        self.git(c, "push", "-q", "origin", "main", "sviluppo")
        lavoro_della_casa.prepara(self.git, c, 14, "casa.txt", "lavoro della casa\n")
        (c / "runs" / "cotti-ordini").mkdir(parents=True)
        (c / "runs" / "ramo-base.txt").write_text("sviluppo\n", encoding="utf-8")
        (c / ".venv" / "bin").mkdir(parents=True)
        _eseguibile(c / ".venv" / "bin" / "python", f'#!/bin/bash\nexec "{sys.executable}" "$@"\n')
        bin_finti = self.dir / "bin"
        bin_finti.mkdir()
        _eseguibile(bin_finti / "pgrep", "#!/bin/bash\nexit 1\n")  # la casa non sta lavorando
        self.env.update({"PATH": f"{bin_finti}:{os.environ['PATH']}", "CASA_RADICE": str(c), "RAMO_BASE": "sviluppo",
                         "REGISTRO_PROVA": str(self.registro)})

    def lancia(self) -> tuple[str, str, str]:
        r = subprocess.run(["bash", str(self.casa / SCRIPT)], cwd=str(self.casa), env=self.env,
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        cotti = self.casa / "runs" / "cotti-ordini"
        stato = (cotti / "rami-stato.txt").read_text(encoding="utf-8")
        rivedere = (cotti / "rami-da-rivedere.txt").read_text(encoding="utf-8")
        return self.registro.read_text(encoding="utf-8"), stato, rivedere

    def test_nome_con_il_trattino_non_va_dal_revisore_ne_a_land(self):
        registro, stato, rivedere = self.lancia()
        for tema in STRANI:
            self.assertNotIn(f"-- {tema}\n", registro)
            self.assertNotIn(f"land {tema}", registro)
            self.assertIn(tema, rivedere.splitlines())
            self.assertIn(f"ai/{tema}: nome del ramo non valido", stato)
            self.assertIn(f"# ai/{tema}: nome del ramo non valido", rivedere)
        self.assertNotIn("revisore --help", registro)  # nemmeno come primo argomento

    def test_ramo_normale_passa_come_prima(self):
        registro, stato, rivedere = self.lancia()
        self.assertIn('revisore --richiesta Revisione del ramo locale pr-14 -- pr-14', registro)
        self.assertIn("sync land pr-14", registro)
        self.assertIn("pr-14: pubblicato in main", stato)
        self.assertNotIn("pr-14", rivedere.splitlines())

    def test_al_secondo_giro_non_si_scrive_due_volte(self):
        self.lancia()
        _, _, rivedere = self.lancia()
        for tema in STRANI:
            self.assertEqual(rivedere.splitlines().count(tema), 1)

    def test_elenco_non_propone_i_nomi_strani(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            temi = [r["tema"] for r in rami_locali.elenco(self.casa)]
        self.assertEqual(temi, ["pr-14"])
        self.assertEqual(sorted(rami_locali.non_validi(self.casa)), sorted(STRANI))


if __name__ == "__main__":
    unittest.main()
