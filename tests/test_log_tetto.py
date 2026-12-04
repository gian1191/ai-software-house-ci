import tempfile
import unittest
from pathlib import Path

from tools import log_tetto


class LimitaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_piccolo_resta(self):
        f = self.dir / "a.log"
        f.write_text("ciao")
        self.assertFalse(log_tetto.limita(f, 100))
        self.assertEqual(f.read_text(), "ciao")

    def test_file_grande_va_in_copia(self):
        f = self.dir / "a.log"
        f.write_text("x" * 50)
        self.assertTrue(log_tetto.limita(f, 10))
        self.assertFalse(f.exists())
        self.assertEqual((self.dir / "a.log.1").read_text(), "x" * 50)

    def test_secondo_giro_sostituisce_la_copia(self):
        f = self.dir / "a.log"
        f.write_text("a" * 50)
        log_tetto.limita(f, 10)
        f.write_text("b" * 50)
        log_tetto.limita(f, 10)
        self.assertEqual((self.dir / "a.log.1").read_text(), "b" * 50)

    def test_file_mancante(self):
        self.assertFalse(log_tetto.limita(self.dir / "no.log", 10))

    def test_aggiungi_riparte_dopo_il_tetto(self):
        f = self.dir / "a.log"
        f.write_text("x" * 50)
        log_tetto.aggiungi(f, "nuova\n", 10)
        self.assertEqual(f.read_text(), "nuova\n")
        self.assertTrue((self.dir / "a.log.1").exists())

    def test_coda_ritorna_solo_la_fine(self):
        f = self.dir / "a.log"
        f.write_text("0123456789")
        self.assertEqual(log_tetto.coda(f, 4), "6789")
        self.assertEqual(log_tetto.coda(self.dir / "no.log"), "")


class CompattaTest(unittest.TestCase):
    def test_serie_di_saltato_diventa_una(self):
        righe = ["a: SALTATO 1", "a: SALTATO 2", "a: SALTATO 3"]
        self.assertEqual(log_tetto.compatta_stato(righe), ["a: SALTATO 3"])

    def test_altri_ordini_in_mezzo_non_spezzano(self):
        righe = ["a: SALTATO 1", "b: avviato", "a: SALTATO 2"]
        self.assertEqual(log_tetto.compatta_stato(righe), ["b: avviato", "a: SALTATO 2"])

    def test_riga_diversa_dello_stesso_ordine_spezza(self):
        righe = ["a: SALTATO 1", "a: avviato", "a: SALTATO 2"]
        self.assertEqual(log_tetto.compatta_stato(righe), righe)

    def test_file_dry_run_e_applica(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "fila-stato.txt"
            originale = "a: SALTATO 1\na: SALTATO 2\nb: avviato\n"
            f.write_text(originale)
            self.assertEqual(log_tetto.compatta_file(f), (3, 2))
            self.assertEqual(f.read_text(), originale)
            self.assertEqual(log_tetto.compatta_file(f, applica=True), (3, 2))
            self.assertEqual((Path(t) / "fila-stato.txt.copia").read_text(), originale)
            self.assertEqual(f.read_text(), "a: SALTATO 2\nb: avviato\n")


if __name__ == "__main__":
    unittest.main()
