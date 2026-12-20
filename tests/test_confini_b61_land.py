"""Il cancello d'emergenza del land (B61, rilievo R2-8.x): SKIP_TESTS=1 salta le prove solo con EMERGENZA.txt.

Dopo K07 senza il foglio anche TEST_CMD si ignora: il caso «senza foglio» usa il repo finto di K04 con le prove vere,
e una prova rossa nel lavoro deve fermare il land anche con SKIP_TESTS=1.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import test_controlli_da_copia_fidata as k04
from tests import test_land_prove_obbligatorie as k07
from tests import test_session_sync_senza_rifare as base
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)


class CancelloDiEmergenza(base.LandSenzaRifareTest):
    # le due prove di LandSenzaRifareTest non si ripetono qui: serve solo la preparazione del repo finto
    test_main_si_muove_su_altro_file_la_suite_resta_una = None
    test_main_cambia_un_file_condiviso_la_suite_si_rifa = None

    def test_con_il_file_di_emergenza_le_prove_si_saltano(self):
        sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            base.git(wt, "config", *cfg)
        (wt / "pr.txt").write_text("pr\n")
        base.git(wt, "add", "-A")
        base.git(wt, "commit", "-q", "-m", "pr")
        foglio = self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt"
        foglio.parent.mkdir(parents=True, exist_ok=True)  # il setUp di base lo prepara già (K07)
        foglio.write_text("sì\n")  # foglio appena scritto: emergenza recente
        suite = self.tmp / "suite.sh"
        suite.write_text(f"#!/usr/bin/env bash\necho giro >> {self.conta}\n")
        suite.chmod(0o755)
        env = {**senza_claude(), "TEST_CMD": str(suite), "CHECK_CMD": "true", "DOC_CMD": "true", "SKIP_TESTS": "1"}
        esito = subprocess.run([str(sync), "land", "tema"], capture_output=True, text=True, cwd=wt, env=env)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(len(self.conta.read_text().splitlines()), 0)


class CancelloSenzaFoglio(unittest.TestCase):
    """Nessun foglio di emergenza: SKIP_TESTS=1 non basta, la prova rossa del lavoro ferma il land."""
    prepara = k04.LandConCopiaFidata.prepara
    lavoro = k04.LandConCopiaFidata.lavoro
    pubblicato = k04.LandConCopiaFidata.pubblicato
    land = k07.LandSenzaParoleMagiche.land

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b61-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.prepara()

    def test_senza_il_file_di_emergenza_le_prove_girano_comunque(self):
        rotta = "import unittest\nclass R(unittest.TestCase):\n    def test_rosso(self):\n        self.fail('rossa')\n"
        self.lavoro({"tests/test_rosso.py": rotta, ".gitignore": ".venv/\nruns/\nwork/\n__pycache__/\n"})
        self.assertFalse((self.casa / "runs" / "cotti-ordini" / "EMERGENZA.txt").exists())
        esito = self.land(SKIP_TESTS="1")
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("test falliti", esito.stderr)  # le prove sono girate, e la prova rossa ha fermato
        self.assertEqual(self.pubblicato(), self.base_sha)


if __name__ == "__main__":
    unittest.main()
