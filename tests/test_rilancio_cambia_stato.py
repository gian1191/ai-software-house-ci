import tempfile
import unittest
from pathlib import Path

from tools import rilancio_stato, sessione_unica_spezza, stati_sessione

ORA = "2026-11-16T10:00:00"


class TestRilancioCambiaStato(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        self.cartella = self.runs / "s1"
        self.cartella.mkdir()

    def test_non_approvata_diventa_da_rifare_poi_in_corso_con_la_causa(self):
        stati_sessione.registra(self.cartella, "non approvata", "7 cicli", ORA)
        self.assertEqual(rilancio_stato.annota(self.cartella, "non approvata", ORA), "in corso")
        stato = stati_sessione.leggi(self.cartella)
        self.assertEqual([v["a"] for v in stato["storico"]], ["non approvata", "da rifare", "in corso"])
        self.assertIn("rilancio dall'ufficio dopo: non approvata", stato["storico"][1]["causa"])
        self.assertEqual([p.name for p in self.runs.iterdir()], ["s1"])   # nessuna sessione nuova

    def test_sessione_vecchia_senza_file_di_stato(self):
        self.assertEqual(rilancio_stato.annota(self.cartella, "non approvata", ORA), "in corso")
        self.assertEqual([v["a"] for v in stati_sessione.leggi(self.cartella)["storico"]],
                         ["non approvata", "da rifare", "in corso"])

    def test_in_corso_resta_com_e(self):
        self.assertEqual(rilancio_stato.annota(self.cartella, "ferma?", ORA), "in corso")
        self.assertEqual(stati_sessione.leggi(self.cartella)["storico"], [])

    def test_dopo_due_rifacimenti_non_si_rilancia(self):
        stati_sessione.registra(self.cartella, "non approvata", "a", ORA)
        for _ in range(2):
            stati_sessione.registra(self.cartella, "da rifare", "b", ORA)
            stati_sessione.registra(self.cartella, "in corso", "c", ORA)
            stati_sessione.registra(self.cartella, "non approvata", "d", ORA)
        self.assertFalse(rilancio_stato.puo_rilanciare(self.cartella))

    def test_la_prima_volta_si_puo_rilanciare(self):
        stati_sessione.registra(self.cartella, "non approvata", "a", ORA)
        self.assertTrue(rilancio_stato.puo_rilanciare(self.cartella))

    def test_spezza_registra_spezzata_con_la_causa(self):
        stati_sessione.registra(self.cartella, "non approvata", "a", ORA)
        sessione_unica_spezza.spezza(self.runs, "s1", "troppo grande", ORA)
        stato = stati_sessione.leggi(self.cartella)
        self.assertEqual(stato["stato"], "spezzata")
        self.assertEqual(stati_sessione.ultima_causa(stato), "troppo grande")


if __name__ == "__main__":
    unittest.main()
