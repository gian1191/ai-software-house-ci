import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sistema


class TestSistema(unittest.TestCase):
    def test_nome(self):
        self.assertEqual(sistema.nome("darwin"), "mac")
        self.assertEqual(sistema.nome("linux"), "linux")
        self.assertEqual(sistema.nome("win32"), "altro")

    def test_ha(self):
        self.assertFalse(sistema.ha("comando-che-non-esiste"))
        self.assertTrue(sistema.ha("python3") or sistema.ha("sh"))

    def test_cartella_registri_mac_e_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp)
            mac = sistema.cartella_registri(casa, "darwin")
            self.assertEqual(mac, casa / "Library" / "Logs")
            self.assertTrue(mac.is_dir())
            linux = sistema.cartella_registri(casa, "linux")
            self.assertEqual(linux, casa / ".local" / "state" / "ai-software-house" / "log")
            self.assertTrue(linux.is_dir())

    def test_gestore_servizi(self):
        self.assertEqual(sistema.gestore_servizi("darwin"), "launchd")
        with mock.patch.object(sistema, "ha", return_value=True):
            self.assertEqual(sistema.gestore_servizi("linux"), "systemd")
        with mock.patch.object(sistema, "ha", return_value=False):
            self.assertEqual(sistema.gestore_servizi("linux"), "nessuno")
            self.assertEqual(sistema.gestore_servizi("win32"), "nessuno")


class TestRigaDiComando(unittest.TestCase):
    def lancia(self, *argomenti):
        uscita, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(errori):
            codice = sistema.main(list(argomenti))
        return codice, uscita.getvalue(), errori.getvalue()

    def test_gestore_e_registri(self):
        with mock.patch.object(sistema, "gestore_servizi", return_value="systemd"):
            self.assertEqual(self.lancia("gestore")[:2], (0, "systemd\n"))
        with mock.patch.object(sistema, "cartella_registri", return_value=Path("/i/registri")):
            self.assertEqual(self.lancia("registri")[:2], (0, "/i/registri\n"))

    def test_richiesta_sbagliata(self):
        for argomenti in ((), ("altro",), ("gestore", "di più")):
            codice, uscita, errori = self.lancia(*argomenti)
            self.assertEqual((codice, uscita), (2, ""))
            self.assertIn("Uso:", errori)

    def test_avvio_come_programma(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["sistema"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.sistema", None)
            runpy.run_module("tools.sistema", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
