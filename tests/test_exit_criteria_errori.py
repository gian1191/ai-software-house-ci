"""Copertura di tools/exit_criteria.py: cartella assente, timeout (byte e testo), errore di esecuzione."""
import subprocess
import tempfile
import unittest
from unittest import mock

from tools import exit_criteria as ec


class ErroriTest(unittest.TestCase):
    def test_cartella_inesistente(self):
        ok, testo = ec.run_exit_criteria("/non/esiste/mai", ["true"])
        self.assertFalse(ok)
        self.assertIn("Cartella worktree inesistente", testo)

    def test_timeout_con_output_in_byte(self):
        errore = subprocess.TimeoutExpired("x", 1, output=b"uscita", stderr=b"errore")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(subprocess, "run", side_effect=errore):
            ok, testo = ec.run_exit_criteria(tmp, ["lento"], timeout=1)
        self.assertFalse(ok)
        self.assertIn("timeout scaduto dopo 1 secondi", testo)
        self.assertIn("uscita", testo)
        self.assertIn("(timeout)", testo)

    def test_timeout_con_output_testuale(self):
        errore = subprocess.TimeoutExpired("x", 1)
        errore.stdout, errore.stderr = "fuori", "dentro"
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(subprocess, "run", side_effect=errore):
            _, testo = ec.run_exit_criteria(tmp, ["lento"])
        self.assertIn("fuori", testo)
        self.assertIn("dentro", testo)

    def test_errore_di_esecuzione(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(subprocess, "run", side_effect=RuntimeError("boom")):
            ok, testo = ec.run_exit_criteria(tmp, ["x"])
        self.assertFalse(ok)
        self.assertIn("errore nell'esecuzione: boom", testo)


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
