"""Copertura del blocco di avvio di tools/controllo_utf8.py."""
import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


class AvvioTest(unittest.TestCase):
    def _avvia(self, cartella):
        with mock.patch("sys.argv", ["x", cartella]), redirect_stdout(io.StringIO()) as u:
            with self.assertRaises(SystemExit) as e:
                runpy.run_module("tools.controllo_utf8", run_name="__main__")
        return e.exception.code, u.getvalue()

    def test_cartella_pulita(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_text("ciao", encoding="utf-8")
            codice, testo = self._avvia(tmp)
        self.assertEqual(codice, 0)
        self.assertIn("0 file con problemi", testo)

    def test_file_con_bom_e_con_byte_non_validi(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_bytes(b"\xef\xbb\xbfciao")
            (Path(tmp) / "b.md").write_bytes(b"\xff\xfe")
            codice, testo = self._avvia(tmp)
        self.assertEqual(codice, 1)
        self.assertIn("a.txt: BOM", testo)
        self.assertIn("b.md: byte non UTF-8", testo)

    def test_senza_argomenti_usa_la_cartella_corrente(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("os.getcwd", return_value=tmp), \
                mock.patch("sys.argv", ["x"]), redirect_stdout(io.StringIO()):
            with mock.patch("pathlib.Path.rglob", return_value=[]):
                with self.assertRaises(SystemExit) as e:
                    runpy.run_module("tools.controllo_utf8", run_name="__main__")
        self.assertEqual(e.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
