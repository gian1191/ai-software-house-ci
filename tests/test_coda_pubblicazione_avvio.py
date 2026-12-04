"""Copertura del blocco «if __name__» di tools/coda_pubblicazione.py (prova rapida manuale)."""
import io
import runpy
import unittest
from contextlib import redirect_stdout


class AvvioTest(unittest.TestCase):
    def test_prova_manuale_stampa_coda_ed_esito(self):
        with redirect_stdout(io.StringIO()) as uscita:
            runpy.run_module("tools.coda_pubblicazione", run_name="__main__")
        testo = uscita.getvalue()
        self.assertIn("Test filtra_coda:", testo)
        self.assertIn("da_pubblicare:", testo)
        self.assertIn("Test esito_giro:", testo)
        self.assertIn("unite 2, rifiutate 1, ferme 2", testo)


if __name__ == "__main__":
    unittest.main()
