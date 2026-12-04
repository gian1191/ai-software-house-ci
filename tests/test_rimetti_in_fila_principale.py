"""Copertura di tools/rimetti_in_fila.py: principale() con percorsi sicuri, errori e avvio."""
import io
import os
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tools import rimetti_in_fila as rf


class PrincipaleTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.addCleanup(os.chdir, self._cwd)

    def test_stampa_il_motivo_quando_rimette(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            with mock.patch.object(rf, "rimetti", return_value="rimessa") as r, redirect_stdout(io.StringIO()) as u:
                self.assertEqual(rf.principale(["s", "o.txt", "stato.txt", "fila.txt"]), 0)
            self.assertEqual(u.getvalue().strip(), "rimessa")
            r.assert_called_once()

    def test_errore_di_disco_non_stampa(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            with mock.patch.object(rf, "rimetti", side_effect=OSError("no")), redirect_stdout(io.StringIO()) as u:
                self.assertEqual(rf.principale(["s", "o.txt", "stato.txt", "fila.txt"]), 0)
            self.assertEqual(u.getvalue(), "")

    def test_percorso_fuori_cartella_vale_uno(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            self.assertEqual(rf.principale(["s", "o.txt", "/etc/passwd", "fila.txt"]), 1)

    def test_argomenti_sbagliati_non_fanno_niente(self):
        self.assertEqual(rf.principale([]), 0)

    def test_avvio_come_programma(self):
        with mock.patch("sys.argv", ["x"]):
            with self.assertRaises(SystemExit) as e:
                runpy.run_module("tools.rimetti_in_fila", run_name="__main__")
        self.assertEqual(e.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
