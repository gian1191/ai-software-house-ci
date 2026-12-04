"""Rami su GitHub salvati come tag e tolti: git vero su un origin finto, gh e ps finti."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tools import pulizia_rami_remoti as remoti


class RamiRemotiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.origin = Path(tmp.name) / "origin.git"
        self.cwd = Path(tmp.name) / "copia"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.cwd)], check=True, capture_output=True)
        self.git("-c", "user.name=p", "-c", "user.email=p@p", "commit", "-q", "--allow-empty", "-m", "uno")
        self.sha = self.git("rev-parse", "HEAD")
        for ramo in ("main", "sviluppo", "archivio/s1", "ai-house/s2", "ai-house/s3"):
            self.git("push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        self.aperte = [{"headRefName": "ai-house/s3", "baseRefName": "sviluppo"}]
        self.gh_rotto = False

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.cwd, check=True, capture_output=True, text=True).stdout.strip()

    def esegui(self, comando, **extra):
        if comando[0] == "ps":
            return subprocess.CompletedProcess(comando, 0, "", "")
        if comando[0] == "gh":
            dati = self.aperte if "open" in comando else []
            return subprocess.CompletedProcess(comando, int(self.gh_rotto), json.dumps(dati), "")
        return subprocess.run(comando, **extra)

    def su_origin(self, tipo):
        return self.git("ls-remote", "--refs", tipo, "origin")

    def test_mostra_soltanto(self):
        righe = remoti.passo(self.cwd, self.esegui, adesso=time.time() + 72 * 3600)
        self.assertEqual(len(righe), 2)
        self.assertIn("archivio/s1", self.su_origin("--heads"))
        self.assertEqual(self.su_origin("--tags"), "")

    def test_salva_il_tag_e_toglie(self):
        remoti.passo(self.cwd, self.esegui, applica=True, adesso=time.time() + 72 * 3600)
        rami = self.su_origin("--heads")
        self.assertNotIn("archivio/s1", rami)
        self.assertNotIn("ai-house/s2", rami)
        for ramo in ("main", "sviluppo", "ai-house/s3"):
            self.assertIn(ramo, rami)
        for tag in ("refs/tags/archivio/s1", "refs/tags/archivio/s2"):
            self.assertIn(f"{self.sha}\t{tag}", self.su_origin("--tags"))

    def test_ramo_recente_senza_pr_resta(self):
        remoti.passo(self.cwd, self.esegui, applica=True)
        self.assertIn("ai-house/s2", self.su_origin("--heads"))

    def test_tag_gia_preso_da_altro_lavoro(self):
        self.git("-c", "user.name=p", "-c", "user.email=p@p", "commit", "-q", "--allow-empty", "-m", "due")
        self.git("push", "-q", "origin", "HEAD:refs/tags/archivio/s1")
        righe = remoti.passo(self.cwd, self.esegui, applica=True)
        self.assertIn(f"archivio/s1-{self.sha[:8]}", righe[0])
        self.assertNotIn("refs/heads/archivio/s1", self.su_origin("--heads"))

    def test_gh_non_risponde(self):
        self.gh_rotto = True
        righe = remoti.passo(self.cwd, self.esegui, applica=True)
        self.assertIn("non tolgo niente", righe[0])
        self.assertIn("archivio/s1", self.su_origin("--heads"))

    def test_fase_scrive_nel_registro(self):
        righe = remoti.fase(self.cwd, "oggi", True, self.esegui)
        registro = (self.cwd / "runs" / "pulizia-automatica.log").read_text(encoding="utf-8")
        self.assertIn(righe[0], registro)


if __name__ == "__main__":
    unittest.main()
