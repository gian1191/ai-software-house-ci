"""Test per tools/exit_criteria.py"""

import unittest
import tempfile
import os
import time
from pathlib import Path

from tools.exit_criteria import run_exit_criteria


class TestExitCriteria(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        # Pulizia directory temporanea
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_empty_list(self):
        """Lista vuota: ok=True, feedback vuoto"""
        ok, feedback = run_exit_criteria(self.temp_dir, [])
        self.assertTrue(ok)
        self.assertEqual(feedback, "")

    def test_true_command(self):
        """Comando 'true' (exit code 0): ok=True"""
        ok, feedback = run_exit_criteria(self.temp_dir, ["true"])
        self.assertTrue(ok)
        self.assertEqual(feedback, "")

    def test_false_command(self):
        """Comando 'false' (exit code 1): ok=False, feedback contiene dettagli"""
        ok, feedback = run_exit_criteria(self.temp_dir, ["false"])
        self.assertFalse(ok)
        self.assertIn("Comando fallito: false", feedback)
        self.assertIn("Exit code: 1", feedback)

    def test_command_with_output(self):
        """Comando che stampa testo e fallisce: il testo è nel feedback"""
        # Crea uno script che stampa qualcosa e fallisce
        script_path = Path(self.temp_dir) / "fail_with_output.sh"
        script_path.write_text("#!/bin/bash\necho 'ERRORE: qualcosa è andato storto'\necho 'Dettaglio: linea 2'\nexit 42\n")
        script_path.chmod(0o755)

        ok, feedback = run_exit_criteria(self.temp_dir, ["./fail_with_output.sh"])
        self.assertFalse(ok)
        self.assertIn("ERRORE: qualcosa è andato storto", feedback)
        self.assertIn("Dettaglio: linea 2", feedback)
        self.assertIn("Exit code: 42", feedback)

    def test_timeout(self):
        """Comando che supera il timeout: conta come fallito"""
        # Comando che dorme più del timeout (1 secondo)
        ok, feedback = run_exit_criteria(self.temp_dir, ["sleep 2"], timeout=1)
        self.assertFalse(ok)
        self.assertIn("sleep 2", feedback)
        self.assertIn("timeout", feedback.lower())
        self.assertIn("Exit code: -1", feedback)


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
