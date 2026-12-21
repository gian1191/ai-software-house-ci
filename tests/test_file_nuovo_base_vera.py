"""B99: un file che esiste solo in `sviluppo` non si riscrive da zero; la base è quella vera della sessione."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import file_nuovo_sessione, workspace
from tools.workspace import Edit

VECCHIO = "".join(f"riga_{i} = {i}  # c'era già\n" for i in range(12))
NUOVO = "".join(f"scritto_da_zero_{i} = {i}\n" for i in range(12))


class FileNuovoBaseVeraTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "T")
        self.git("config", "user.email", "t@t")
        (self.repo / "comune.txt").write_text("c'era anche in main\n")
        self.git("add", ".")
        self.git("commit", "-qm", "main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        # la brutta copia ha un file che la bella copia (main) non ha
        self.git("checkout", "-qb", "sviluppo")
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "solo_sviluppo.py").write_text(VECCHIO)
        self.git("add", ".")
        self.git("commit", "-qm", "sviluppo")
        self.base = self.git("rev-parse", "HEAD")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def test_file_solo_in_sviluppo_non_si_riscrive_da_zero(self):
        with self.assertRaises(ValueError) as ctx:
            workspace.apply_edits(self.repo, [Edit("tools/solo_sviluppo.py", "", NUOVO)], [], base=self.base)
        self.assertIn("esiste già", str(ctx.exception))
        self.assertEqual((self.repo / "tools" / "solo_sviluppo.py").read_text(), VECCHIO)

    def test_anche_con_l_applicazione_parziale(self):
        scritti, errori = workspace.apply_edits_partial(
            self.repo, [Edit("tools/solo_sviluppo.py", "", NUOVO)], [], base=self.base)
        self.assertEqual(scritti, [])
        self.assertTrue(any("esiste già" in e for e in errori))
        self.assertEqual((self.repo / "tools" / "solo_sviluppo.py").read_text(), VECCHIO)

    def test_file_creato_dalla_sessione_si_puo_riscrivere(self):
        workspace.apply_edits(self.repo, [Edit("tools/mio.py", "", VECCHIO)], [], base=self.base)
        self.git("add", ".")
        self.git("commit", "-qm", "ciclo 1 della sessione")
        workspace.apply_edits(self.repo, [Edit("tools/mio.py", "", NUOVO)], [], base=self.base)
        self.assertEqual((self.repo / "tools" / "mio.py").read_text(), NUOVO)
        self.assertTrue(file_nuovo_sessione.creato_dalla_sessione(self.repo, "tools/mio.py", self.base))

    def test_base_non_nota_si_rifiuta(self):
        (self.repo / "tools" / "mio.py").write_text(VECCHIO)  # nemmeno main ce l'ha
        for base in (None, ""):
            with self.subTest(base=base):
                self.assertFalse(file_nuovo_sessione.creato_dalla_sessione(self.repo, "tools/mio.py", base))
                with self.assertRaises(ValueError):
                    workspace.apply_edits(self.repo, [Edit("tools/mio.py", "", NUOVO)], [], base=base)
        self.assertFalse(file_nuovo_sessione.creato_dalla_sessione(self.repo, "tools/mio.py"))
        self.assertEqual((self.repo / "tools" / "mio.py").read_text(), VECCHIO)

    def test_main_non_conta_piu(self):
        # con la base fissa su origin/main il file sembrava nuovo: ora conta solo la base della sessione
        self.assertFalse(file_nuovo_sessione.creato_dalla_sessione(self.repo, "tools/solo_sviluppo.py", self.base))
        self.assertTrue(file_nuovo_sessione.creato_dalla_sessione(self.repo, "tools/solo_sviluppo.py", "origin/main"))


if __name__ == "__main__":
    unittest.main()
