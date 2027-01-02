"""S39: nei depositi delle prove git non lascia pulizie in sottofondo, che farebbero cadere una prova per caso.

Git è vero. Non si guarda l'orologio: il diario di git dice se ha fatto partire le pulizie."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.senza_pulizie_di_git import FOGLIO, nei_depositi_del_programma
from tools import workspace

IO = ("-c", "user.name=x", "-c", "user.email=x@example.invalid")


class SenzaPulizieTest(unittest.TestCase):
    def setUp(self):
        dove = tempfile.TemporaryDirectory()
        self.addCleanup(dove.cleanup)
        self.base = Path(dove.name).resolve()
        self.diario = self.base / "diario.txt"

    def git(self, *argomenti: str, **voci: str) -> None:
        ambiente = {"PATH": os.environ["PATH"], "HOME": str(self.base), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    **FOGLIO, "GIT_TRACE": str(self.diario), **voci}
        subprocess.run(["git", *IO, *argomenti], cwd=self.base, env=ambiente, capture_output=True, check=True)

    def pulizie(self) -> bool:
        return "maintenance run" in self.diario.read_text(encoding="utf-8")

    def test_salvare_copiare_mandare_e_scaricare(self):
        self.git("init", "-q", "-b", "main", "uno")
        self.git("init", "-q", "--bare", "arrivo.git")
        self.git("-C", "uno", "commit", "-q", "--allow-empty", "-m", "x")
        self.git("clone", "-q", "uno", "copia")
        self.git("-C", "copia", "commit", "-q", "--allow-empty", "-m", "y")
        self.git("-C", "copia", "push", "-q", str(self.base / "arrivo.git"), "HEAD:refs/heads/main")
        self.git("-C", "uno", "fetch", "-q", str(self.base / "copia"))
        self.assertFalse(self.pulizie())

    def test_senza_il_foglio_le_pulizie_partono(self):
        """La controprova: se git cambiasse nome alle pulizie, la prova qui sopra non vedrebbe più niente."""
        self.git("init", "-q", "-b", "main", "uno", GIT_TEMPLATE_DIR="")
        # Qui le pulizie partono davvero: non in sottofondo, se no cadrebbe per caso proprio questa prova.
        self.git("-c", "maintenance.autoDetach=false", "-c", "gc.autoDetach=false", "-C", "uno", "commit", "-q", "--allow-empty", "-m", "x")
        self.assertTrue(self.pulizie())

    def test_il_foglio_vale_per_tutte_le_prove(self):
        self.assertEqual(os.environ["GIT_TEMPLATE_DIR"], FOGLIO["GIT_TEMPLATE_DIR"])
        self.assertTrue((Path(FOGLIO["GIT_TEMPLATE_DIR"]) / "config").is_file())

    def test_le_cartelle_di_sempre_ci_sono(self):
        self.git("init", "-q", "uno")
        for nome in ("hooks", "info"):
            self.assertTrue((self.base / "uno" / ".git" / nome).is_dir(), nome)

    def test_la_cartella_del_modello_si_butta_alla_fine(self):
        fatto = subprocess.run([sys.executable, "-c", "from tests.senza_pulizie_di_git import MODELLO; print(MODELLO, MODELLO.is_dir())"],
                               cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, check=True)
        cartella, c_era = fatto.stdout.rsplit(maxsplit=1)
        self.assertEqual(c_era, "True", fatto.stderr)
        self.assertFalse(Path(cartella).exists())

    def test_i_depositi_creati_dal_programma(self):
        prima = workspace.git_sicuro("fetch")[0]
        self.assertNotIn("maintenance.auto=false", prima)
        nei_depositi_del_programma(self)
        self.assertIn("maintenance.auto=false", workspace.git_sicuro("fetch")[0])
        self.doCleanups()
        self.assertEqual(workspace.git_sicuro("fetch")[0], prima)
