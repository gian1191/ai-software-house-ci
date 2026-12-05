import contextlib
import io
import unittest
from unittest import mock

from tools import land_esito


class TestLandEsito(unittest.TestCase):
    def lancia(self, testo):
        uscita = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(testo)), contextlib.redirect_stdout(uscita):
            return land_esito.main(), uscita.getvalue()

    def test_rifiuto_certo(self):
        codice, testo = self.lancia("Prove ...\nSONAR BLOCCA: righe nuove o cambiate non coperte da nessuna prova: a.py:28\n")
        self.assertEqual(codice, 0)
        self.assertIn("a.py:28", testo)

    def test_guasto_passeggero_si_ritenta(self):
        self.assertEqual(self.lancia("SONAR BLOCCA: Sonar non risponde\nERRORE: push rifiutato\n")[0], 1)


if __name__ == "__main__":
    unittest.main()
