"""Avvisi sull'ordine prima del lancio (modulo test_…, file grande senza file nuovo, nomi delle funzioni mancanti)."""
import tempfile
import unittest
from pathlib import Path

from tools import controllo_ordine


class Avvisi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "tools").mkdir()
        (self.radice / "tools" / "grande.py").write_text("x = 1\n" * 500)
        (self.radice / "tools" / "piccolo.py").write_text("x = 1\n" * 10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_modulo_test(self):
        t = "FILE NUOVO: tools/test_ombra.py\nfunzione calcola_ombra(pr)"
        self.assertTrue(any("test_" in a for a in controllo_ordine.avvisi(t, self.radice)))

    def test_file_grande_senza_file_nuovo(self):
        a = controllo_ordine.avvisi("Modifica tools/grande.py aggiungendo la rotta nuova_rotta", self.radice)
        self.assertTrue(any("500 righe" in x for x in a))

    def test_file_piccolo_ok(self):
        self.assertEqual(controllo_ordine.avvisi("Modifica tools/piccolo.py: usa funzione_nuova", self.radice), [])

    def test_modulo_senza_nomi_di_funzione(self):
        a = controllo_ordine.avvisi("FILE NUOVO: tools/ombra.py\nfa una cosa utile", self.radice)
        self.assertTrue(any("nomi delle funzioni" in x for x in a))

    def test_ordine_ben_scritto_nessun_avviso(self):
        t = "FILE NUOVO: tools/ombra.py\ncon la funzione calcola_ombra(pr) e la costante soglia_massima"
        self.assertEqual(controllo_ordine.avvisi(t, self.radice), [])


if __name__ == "__main__":
    unittest.main()
