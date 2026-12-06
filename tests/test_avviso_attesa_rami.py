"""Avviso di attesa: scrittura del registro che fallisce, uso da riga di comando e avvio come programma."""
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import avviso_attesa


class RamiRari(unittest.TestCase):
    def test_registro_non_scrivibile_non_impedisce_l_avviso(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Path, "write_text", side_effect=OSError):
            self.assertTrue(avviso_attesa.da_mandare("k", Path(d), adesso=10_000_000))

    def test_main_con_quattro_argomenti_avvisa(self):
        with mock.patch.object(avviso_attesa, "avvisa") as av:
            self.assertEqual(avviso_attesa.main(["k", "a", "b", "c"]), 0)
        av.assert_called_once_with("k", "a", "b", "c")

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["avviso_attesa"]), self.assertRaises(SystemExit) as e:
            runpy.run_module("tools.avviso_attesa", run_name="__main__")
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
