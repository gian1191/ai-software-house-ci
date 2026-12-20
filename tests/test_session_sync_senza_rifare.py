import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)

REPO = Path(__file__).resolve().parent.parent


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


class LandSenzaRifareTest(unittest.TestCase):
    """Lo script `land` in un repo finto: main si muove durante la suite, la suite si rifà solo se serve."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        self.root = self.tmp / "root"
        subprocess.run(["git", "clone", "-q", str(origin), str(self.root)], check=True, capture_output=True)
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.root, "config", *cfg)
        (self.root / "tools").mkdir()
        for nome in ("session_sync.sh", "land_senza_rifare.py", "verde_pubblico_prova.py",  # K07: land chiede il verde
                     "percorso_sicuro.py"):  # B13: land_senza_rifare legge i file nuovi di main dentro il worktree
            shutil.copy(REPO / "tools" / nome, self.root / "tools" / nome)
        (self.root / "tools" / "__init__.py").write_text("")
        (self.root / "requirements.txt").write_text("a\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        self.altro = self.tmp / "altro"
        subprocess.run(["git", "clone", "-q", str(origin), str(self.altro)], check=True, capture_output=True)
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.altro, "config", *cfg)
        (self.root / "runs").mkdir()  # lo script ci scrive il blocco Sonar se manca il controllo
        # K07: i comandi finti (TEST_CMD ecc.) valgono solo con il foglio di emergenza recente
        (self.root / "runs" / "cotti-ordini").mkdir()
        (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("prova\n")
        self.conta = self.tmp / "conta.txt"
        self.conta.write_text("")
        self.controlli = self.tmp / "controlli.txt"
        self.controlli.write_text("")

    def _land(self, file_che_main_cambia, testo_di_main="x", file_della_pr="pr.txt", muovi=True):
        sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(wt, "config", *cfg)
        (wt / file_della_pr).parent.mkdir(parents=True, exist_ok=True)
        (wt / file_della_pr).write_text("pr\n")
        git(wt, "add", "-A")
        git(wt, "commit", "-q", "-m", "pr")
        finto = self.tmp / "suite.sh"
        finto.write_text(
            "#!/usr/bin/env bash\n"
            f"if [ ! -s {self.conta} ] && {'true' if muovi else 'false'}; then\n"
            f"  cd {self.altro} && git pull -q origin main && mkdir -p \"$(dirname {file_che_main_cambia})\""
            f" && echo '{testo_di_main}' >> {file_che_main_cambia} && git add -A"
            " && git commit -q -m 'altra PR' && git push -q origin HEAD:main\n"
            "fi\n"
            f"echo \"giro $1\" >> {self.conta}\n"
        )
        finto.chmod(0o755)
        env = {**senza_claude(), "TEST_CMD": f'{finto} "$PROVE_DA"', "CHECK_CMD": f"echo controllo >> {self.controlli}",
               "DOC_CMD": "true"}
        esito = subprocess.run([str(sync), "land", "tema"], capture_output=True, text=True, cwd=wt, env=env)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        return len(self.conta.read_text().splitlines())

    def giri(self):
        return self.conta.read_text().split("\n")[:-1]

    def test_main_si_muove_su_altro_file_la_suite_resta_una(self):
        self.assertEqual(self._land("altro.txt"), 1)
        self.assertEqual(self.giri(), ["giro origin/main"])
        self.assertEqual(len(self.controlli.read_text().splitlines()), 1)

    def test_main_cambia_un_file_condiviso_la_suite_si_rifa(self):
        self.assertEqual(self._land("requirements.txt"), 2)
        self.assertEqual(self.giri(), ["giro origin/main", "giro origin/main"])
        self.assertEqual(len(self.controlli.read_text().splitlines()), 2)  # tutto da capo

    def test_prova_nuova_di_main_sul_file_della_pr_rilancia_solo_le_prove_mirate(self):  # B13
        self.assertEqual(self._land("tests/test_a.py", "from tools import a", file_della_pr="tools/a.py"), 2)
        primo, secondo = self.giri()
        self.assertEqual(primo, "giro origin/main")
        provata = secondo.split()[1]  # le prove mirate partono dal main già provato: file della PR e nuovi di main
        self.assertRegex(provata, r"^[0-9a-f]{40}$")
        self.assertEqual(len(self.controlli.read_text().splitlines()), 1)  # i controlli sul diff non si rifanno

    def test_file_nuovo_di_main_senza_legami_non_rilancia_niente(self):  # B13: veloce come oggi
        self.assertEqual(self._land("tools/b.py", "import json", file_della_pr="tools/a.py"), 1)

    def registro(self):
        return (self.root / "runs" / "land-esiti.log").read_text().splitlines()

    def corto(self, rif):
        return subprocess.run(["git", "-C", str(self.root), "rev-parse", "--short", rif], check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_prove_non_rifatte_lascia_una_riga_prima_di_pubblicato(self):  # B34
        provata = self.corto("origin/main")
        self.assertEqual(self._land("altro.txt"), 1)
        git(self.root, "fetch", "-q", "origin")
        nuova = self.corto("origin/main~1")  # la base mossa dall'altra PR, sotto il lavoro pubblicato
        righe = self.registro()
        salto = [i for i, riga in enumerate(righe) if "prove non rifatte" in riga]
        pubblicato = [i for i, riga in enumerate(righe) if ": pubblicato " in riga]
        self.assertEqual(len(salto), 1, righe)
        self.assertLess(salto[0], pubblicato[0])
        self.assertIn(f"land tema: prove non rifatte: main da {provata} a {nuova}, 1 file cambiati in main, "
                      "nessuno in comune", righe[salto[0]])

    def test_land_normale_non_scrive_prove_non_rifatte(self):  # B34
        for file_che_main_cambia, muovi, della_pr in (("requirements.txt", True, "pr.txt"), ("altro.txt", False, "pr2.txt")):
            with self.subTest(file=file_che_main_cambia, muovi=muovi):
                self._land(file_che_main_cambia, muovi=muovi, file_della_pr=della_pr)
                self.assertTrue(any(": pubblicato " in riga for riga in self.registro()))
                self.assertFalse([riga for riga in self.registro() if "prove non rifatte" in riga])
                (self.root / "runs" / "land-esiti.log").unlink()
                (self.root / "runs" / "sonar-blocco.txt").unlink(missing_ok=True)  # nella casa finta Sonar non c'è
                subprocess.run([str(self.root / "tools" / "session_sync.sh"), "finish", "tema"], check=True,
                               capture_output=True, cwd=self.root)


if __name__ == "__main__":
    unittest.main()
