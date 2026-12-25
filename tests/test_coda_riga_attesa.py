"""S19c: la riga «In attesa» della coda va nel canale degli errori, e la promozione la legge lì.

Le due parti si tengono insieme: se `load_guard` cambia canale e `promozione_passi` no, l'attesa resta muta.
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tools import load_guard, promozione_passi as pp

RADICE = Path(__file__).resolve().parents[1]
FINTO = ["echo", "uscita-del-lavoro"]


class RigaAttesa(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": tmp.name, "LOAD_GUARD_OFF": "",
                                             "LOAD_GUARD_MAX_LOAD": "100000", "LOAD_GUARD_MIN_FREE": "0"})
        patch.start()
        self.addCleanup(patch.stop)

    def occupa(self):
        """Tiene l'unico posto delle suite; chi arriva dopo resta in coda finché non si chiama `libera`."""
        posto = load_guard._try_take("suite")
        self.assertIsNotNone(posto)
        riserva = threading.Timer(30, posto.release)  # se la riga non arriva la prova è rossa, non appesa
        riserva.start()
        self.addCleanup(riserva.cancel)
        self.addCleanup(posto.release)
        return posto.release

    def test_la_coda_usata_a_mano_non_sporca_l_uscita_del_lavoro(self):
        libera = self.occupa()
        comando = [sys.executable, "-m", "tools.load_guard", "run", "suite", "--", *FINTO]
        with subprocess.Popen(comando, cwd=RADICE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as coda:
            riga = coda.stderr.readline()
            libera()
            uscita, _ = coda.communicate(timeout=60)
        self.assertIn("In attesa", riga)
        self.assertEqual(uscita, "uscita-del-lavoro\n")

    def test_la_promozione_mostra_ancora_l_attesa_della_coda_vera(self):
        libera = self.occupa()
        schermo = io.StringIO()

        def scrivi(testo):
            schermo.write(testo + "\n")
            if "In attesa" in testo:
                libera()

        comando = [sys.executable, "-m", "tools.load_guard", "run", "suite", "--", *FINTO]
        with mock.patch.object(pp, "scrivi", scrivi), contextlib.redirect_stdout(schermo):
            esito = pp.lancia_prove(comando, str(RADICE), timeout=60, battito=1)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("⏳ In attesa", schermo.getvalue())
        self.assertNotIn("In attesa", esito.stdout)


if __name__ == "__main__":
    unittest.main()
