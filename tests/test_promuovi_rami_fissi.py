import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import promuovi


def git(cartella, *args):
    r = subprocess.run(["git", *args], cwd=cartella, capture_output=True, text=True, check=True)
    return r.stdout.strip()


class RamiFissiTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        radice = Path(d.name)
        remoto, self.lavoro = radice / "remoto.git", radice / "lavoro"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True)
        subprocess.run(["git", "clone", "-q", str(remoto), str(self.lavoro)], check=True, capture_output=True)
        git(self.lavoro, "config", "user.name", "t")
        git(self.lavoro, "config", "user.email", "t@t")
        git(self.lavoro, "checkout", "-q", "-b", "main")
        self.scrivi("tools/produzione_manifesto.txt", "tools/\n")
        self.commit("inizio")
        git(self.lavoro, "push", "-q", "origin", "main")
        git(self.lavoro, "checkout", "-q", "-b", "sviluppo")
        self.scrivi("tools/a.py", "A = 1\n")
        self.commit("prima modifica")
        self.provato = git(self.lavoro, "rev-parse", "--short", "HEAD")
        prima = os.getcwd()
        os.chdir(self.lavoro)
        self.addCleanup(os.chdir, prima)

    def scrivi(self, nome, testo):
        file = self.lavoro / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo)

    def commit(self, titolo):
        git(self.lavoro, "add", ".")
        git(self.lavoro, "commit", "-qm", titolo)

    def test_sviluppo_si_muove_durante_le_prove(self):
        visti = []

        def verifica(_albero):
            self.scrivi("tools/b.py", "B = 1\n")
            self.commit("arrivata dopo")

        esito = promuovi.promuovi("sviluppo", "origin/main", pubblica=True, verifica=verifica, ci=visti.append)
        self.assertIn("promosso in main", esito)
        git(self.lavoro, "fetch", "-q", "origin")
        titolo = git(self.lavoro, "log", "-1", "--format=%B", "origin/main")
        self.assertIn(f"Promozione da sviluppo {self.provato}", titolo)
        self.assertNotIn("arrivata dopo", titolo)
        self.assertNotIn("tools/b.py", git(self.lavoro, "ls-tree", "-r", "--name-only", "origin/main"))
        self.assertTrue(visti[0].startswith(self.provato))

    def test_main_si_muove_durante_le_prove_e_non_viene_sovrascritto(self):
        def verifica(_albero):
            altro = git(self.lavoro, "commit-tree", "origin/main^{tree}", "-p", "origin/main", "-m", "altra promozione")
            git(self.lavoro, "push", "-q", "origin", f"{altro}:refs/heads/main")
            git(self.lavoro, "fetch", "-q", "origin")

        with self.assertRaises(RuntimeError):
            promuovi.promuovi("sviluppo", "origin/main", pubblica=True, verifica=verifica)
        git(self.lavoro, "fetch", "-q", "origin")
        self.assertEqual(git(self.lavoro, "log", "-1", "--format=%s", "origin/main"), "altra promozione")


if __name__ == "__main__":
    unittest.main()
