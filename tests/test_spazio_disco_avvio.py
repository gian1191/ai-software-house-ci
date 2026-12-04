"""Copertura di tools/spazio_disco.py: riga dello spazio attuale e avvio da riga di comando."""
import io
import runpy
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tools import spazio_disco as sd


class SpazioTest(unittest.TestCase):
    def test_riga_attuale(self):
        with mock.patch.object(sd, "leggi_spazio", return_value=(55.0, 228.0)):
            self.assertEqual(sd.riga_spazio_attuale(), "Disco: 55.0 GB liberi su 228.0 GB (ok)")

    def _avvia(self, libero):
        usage = mock.Mock(free=int(libero * 1024**3), total=100 * 1024**3)
        with mock.patch("shutil.disk_usage", return_value=usage), redirect_stdout(io.StringIO()) as uscita:
            with self.assertRaises(SystemExit) as e:
                runpy.run_module("tools.spazio_disco", run_name="__main__")
        return e.exception.code, uscita.getvalue()

    def test_avvio_esce_con_uno_se_critico(self):
        codice, testo = self._avvia(2)
        self.assertEqual(codice, 1)
        self.assertIn("critico", testo)

    def test_avvio_esce_con_zero_se_ok(self):
        self.assertEqual(self._avvia(50)[0], 0)


if __name__ == "__main__":
    unittest.main()
