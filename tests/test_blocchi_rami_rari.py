"""Rami rari di coda e blocchi: invio protetto, orari illeggibili, registro non scrivibile, uso da riga di comando."""
import io
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tools import controlli_pubblici, promozione_pubblica as copia, push_unico, registro_temi


class InvioProtetto(unittest.TestCase):
    def test_il_vero_invio_passa_dal_blocco_un_solo_push(self):
        attesa = subprocess.CompletedProcess(["x"], copia.IN_ATTESA, stdout="", stderr="aspetto")
        with mock.patch.object(copia, "SCRIPT", Path(__file__)), \
                mock.patch.object(push_unico, "proteggi", return_value=attesa) as p:
            esito = controlli_pubblici.esame("a" * 40, "casa/x", esegui=subprocess.run)
            controlli_pubblici.esame("a" * 40, "casa/x", esegui=subprocess.run, guide="tecnica")
        self.assertEqual(esito.stato, controlli_pubblici.ATTESA)
        # S24: con gli stessi file ma un altro segno delle guide è un invio nuovo
        self.assertEqual([c.args[2] for c in p.call_args_list], ["a" * 40, "a" * 40 + " tecnica"])


class PushUnicoRami(unittest.TestCase):
    def test_orario_illeggibile_vale_zero(self):
        self.assertEqual(push_unico._epoca("non è una data"), 0.0)

    def test_registro_non_scrivibile_non_solleva(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Path, "write_text", side_effect=OSError):
            push_unico._segna("casa/x", "a" * 40, Path(d))


class RegistroTemiRiga(unittest.TestCase):
    def test_scrivi_chi_e_uso(self):
        with mock.patch.object(registro_temi, "scrivi") as s:
            self.assertEqual(registro_temi.main(["scrivi", "t", "a.py"]), 0)
        s.assert_called_once()
        with mock.patch.object(registro_temi, "chi", return_value="tema t"), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(registro_temi.main(["chi", "t"]), 0)
        self.assertEqual(out.getvalue().strip(), "tema t")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(registro_temi.main([]), 2)

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["registro_temi"]), redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as e:
            runpy.run_module("tools.registro_temi", run_name="__main__")
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
