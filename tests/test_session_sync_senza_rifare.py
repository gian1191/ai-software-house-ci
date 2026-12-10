import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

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
        for nome in ("session_sync.sh", "land_senza_rifare.py", "verde_pubblico_prova.py"):  # K07: land chiede il verde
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

    def _land(self, file_che_main_cambia):
        sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(wt, "config", *cfg)
        (wt / "pr.txt").write_text("pr\n")
        git(wt, "add", "-A")
        git(wt, "commit", "-q", "-m", "pr")
        finto = self.tmp / "suite.sh"
        finto.write_text(
            "#!/usr/bin/env bash\n"
            f"if [ ! -s {self.conta} ]; then\n"
            f"  cd {self.altro} && git pull -q origin main && echo x >> {file_che_main_cambia} && git add -A"
            " && git commit -q -m 'altra PR' && git push -q origin HEAD:main\n"
            "fi\n"
            f"echo giro >> {self.conta}\n"
        )
        finto.chmod(0o755)
        env = {**os.environ, "TEST_CMD": str(finto), "CHECK_CMD": "true", "DOC_CMD": "true"}
        esito = subprocess.run([str(sync), "land", "tema"], capture_output=True, text=True, cwd=wt, env=env)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        return len(self.conta.read_text().splitlines())

    def test_main_si_muove_su_altro_file_la_suite_resta_una(self):
        self.assertEqual(self._land("altro.txt"), 1)

    def test_main_cambia_un_file_condiviso_la_suite_si_rifa(self):
        self.assertEqual(self._land("requirements.txt"), 2)


if __name__ == "__main__":
    unittest.main()
