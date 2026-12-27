"""K07: il land chiede da sé il verde pubblico e non ascolta più le «parole magiche» dell'ambiente.

Prove con git vero sul repo finto di K04 (tests/test_controlli_da_copia_fidata.py): i controlli finti stanno nella
base (la copia fidata), e chi pubblica prova a spegnerli con CHECK_CMD=true e TEST_CMD=true.
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests import test_controlli_da_copia_fidata as k04
from tools import promuovi
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)


class LandSenzaParoleMagiche(unittest.TestCase):
    prepara = k04.LandConCopiaFidata.prepara
    lavoro = k04.LandConCopiaFidata.lavoro
    pubblicato = k04.LandConCopiaFidata.pubblicato

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k07-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.prepara(base_land_checks=k04.LAND_CHECKS_BLOCCA)

    def land(self, **variabili):
        """Il land con le variabili date nell'ambiente (CHECK_CMD=true ecc.)."""
        pulito = {k: v for k, v in senza_claude().items()
                  if k not in {"CHECK_CMD", "TEST_CMD", "DOC_CMD", "REGOLE_CMD", "SKIP_CHECKS", "SKIP_TESTS",
                               "LOAD_GUARD_DIR", "LOAD_GUARD_AVVISI", "PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE"}}
        # Un posto suo, non la coda del computer: può avere dentro una suite vera.
        ambiente = {**pulito, "RAMO_BASE": "sviluppo", "LOAD_GUARD_DIR": str(self.tmp / "coda"), **variabili}
        return subprocess.run(["bash", str(self.casa / "tools" / "session_sync.sh"), "land", k04.TEMA], cwd=self.casa,
                              env=ambiente, capture_output=True, text=True, timeout=120, check=False)

    def emergenza(self, minuti_fa: int) -> None:
        foglio = self.casa / "runs" / "cotti-ordini" / "EMERGENZA.txt"
        foglio.parent.mkdir(parents=True, exist_ok=True)
        foglio.write_text("prova\n", encoding="utf-8")
        quando = time.time() - minuti_fa * 60
        os.utime(foglio, (quando, quando))

    def test_comandi_nell_ambiente_ignorati(self):
        self.lavoro({"docs/nota.md": "nota\n"})
        esito = self.land(CHECK_CMD="true", TEST_CMD="true")
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("ignorati", esito.stderr)
        self.assertIn("Sonar: problema", esito.stdout)  # il controllo vero (della base) è girato
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_emergenza_vecchia_non_vale(self):
        self.emergenza(minuti_fa=120)
        self.lavoro({"docs/nota.md": "nota\n"})
        esito = self.land(CHECK_CMD="true", TEST_CMD="true", SKIP_CHECKS="1")
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("ignorati", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_emergenza_recente_vale_a_voce_alta(self):
        self.emergenza(minuti_fa=5)
        testa = self.lavoro({"docs/nota.md": "nota\n"})
        esito = self.land(CHECK_CMD="true", TEST_CMD="true")
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("EMERGENZA", esito.stderr)
        self.assertEqual(self.pubblicato(), testa)


class LandSaltaLeProveSoloConFoglioRecente(unittest.TestCase):
    """SKIP_TESTS=1 da solo: nella base i controlli passano, a fermare il land può essere solo la prova rotta del lavoro."""
    prepara = k04.LandConCopiaFidata.prepara
    lavoro = k04.LandConCopiaFidata.lavoro
    pubblicato = k04.LandConCopiaFidata.pubblicato
    land = LandSenzaParoleMagiche.land
    emergenza = LandSenzaParoleMagiche.emergenza

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k07-prove-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.prepara()

    def test_skip_tests_vale_solo_con_il_foglio_di_meno_di_un_ora(self):
        rotta = "import unittest\nclass R(unittest.TestCase):\n    def test_rosso(self):\n        self.fail('rossa')\n"
        # il repo finto ignora __pycache__: il primo giro lancia le prove, e Python può lasciarlo nel worktree
        testa = self.lavoro({"tests/test_rosso.py": rotta, ".gitignore": ".venv/\nruns/\nwork/\n__pycache__/\n"})
        self.emergenza(minuti_fa=120)
        esito = self.land(SKIP_TESTS="1")
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("test falliti", esito.stderr)  # le prove sono girate lo stesso, e la prova rotta ha fermato
        self.assertEqual(self.pubblicato(), self.base_sha)
        self.emergenza(minuti_fa=5)  # stesso lavoro, stessa parola: cambia solo l'età del foglio
        esito = self.land(SKIP_TESTS="1")
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), testa)


class LandChiedeIlVerde(unittest.TestCase):
    prepara = k04.LandConCopiaFidata.prepara
    lavoro = k04.LandConCopiaFidata.lavoro
    land = k04.LandConCopiaFidata.land
    pubblicato = k04.LandConCopiaFidata.pubblicato

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k07-verde-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.prepara()
        (self.casa / "runs").mkdir(exist_ok=True)
        (self.casa / "runs" / "controlli-pubblici.txt").write_text("1\n", encoding="utf-8")

    def test_senza_verde_nessun_push(self):
        self.lavoro({"docs/nota.md": "nota\n"})
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("manca il verde", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_verde_di_un_altro_commit_non_vale(self):
        self.lavoro({"docs/nota.md": "nota\n"})
        (self.casa / "runs" / "verde-pubblico").mkdir()
        (self.casa / "runs" / "verde-pubblico" / f"{k04.TEMA}.ok").write_text(self.base_sha + "\n", encoding="utf-8")
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_con_il_verde_del_commit_si_pubblica(self):
        testa = self.lavoro({"docs/nota.md": "nota\n"})
        (self.casa / "runs" / "verde-pubblico").mkdir()
        (self.casa / "runs" / "verde-pubblico" / f"{k04.TEMA}.ok").write_text(testa + "\n", encoding="utf-8")
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), testa)


class PromuoviSenzaScorciatoie(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k07-promuovi-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        toppa = mock.patch.object(promuovi, "RADICE_CASA", self.tmp)
        toppa.start()
        self.addCleanup(toppa.stop)

    def emergenza(self, minuti_fa: int) -> None:
        foglio = self.tmp / "runs" / "cotti-ordini" / "EMERGENZA.txt"
        foglio.parent.mkdir(parents=True, exist_ok=True)
        foglio.write_text("prova\n", encoding="utf-8")
        quando = time.time() - minuti_fa * 60
        os.utime(foglio, (quando, quando))

    def corri(self, argv):
        uscita = io.StringIO()
        with redirect_stdout(uscita), mock.patch.object(promuovi, "promuovi", return_value="fatto") as finto:
            codice = promuovi.main(argv)
        return codice, uscita.getvalue(), finto

    def test_senza_prove_senza_foglio_rifiutato(self):
        for opzione in promuovi.SCORCIATOIE:
            with self.subTest(opzione=opzione):
                codice, testo, finto = self.corri([opzione])
                self.assertEqual(codice, 1)
                self.assertIn("EMERGENZA.txt", testo)
                finto.assert_not_called()

    def test_foglio_vecchio_non_vale(self):
        self.emergenza(minuti_fa=120)
        codice, _, finto = self.corri(["--senza-prove"])
        self.assertEqual(codice, 1)
        finto.assert_not_called()

    def test_foglio_recente_vale_a_voce_alta(self):
        self.emergenza(minuti_fa=5)
        codice, testo, finto = self.corri(["--senza-prove"])
        self.assertEqual(codice, 0)
        self.assertIn("EMERGENZA", testo)
        finto.assert_called_once()

    def test_senza_scorciatoie_non_serve_il_foglio(self):
        codice, _, finto = self.corri([])
        self.assertEqual(codice, 0)
        finto.assert_called_once()

    def test_foglio_illeggibile_non_vale(self):
        self.assertFalse(promuovi.emergenza_recente(self.tmp / "non-c-e"))


if __name__ == "__main__":
    unittest.main()
