"""Titolo e «Cosa cambia» delle PR dicono A COSA SERVE il lavoro, in parole semplici."""
import unittest

from tools import testo_pr, titoli_pubblici

ORDINE = ("SPIEGAZIONE SEMPLICE: Serve a leggere i dati salvati dall'app, così non si perdono. Poi il resto.\n"
          "Prepara una funzione che legge un testo JSON e lo trasforma in un dizionario.")


class ScopoTitoliPr(unittest.TestCase):
    def test_scopo_dalla_spiegazione(self):
        self.assertEqual(testo_pr.scopo_ordine(ORDINE), "leggere i dati salvati dall'app, così non si perdono")

    def test_riga_scopo_vince(self):
        self.assertEqual(testo_pr.scopo_ordine("SCOPO: leggere i dati salvati dall'app\n" + ORDINE),
                         "leggere i dati salvati dall'app")

    def test_titolo_con_scopo_e_ripiego(self):
        self.assertEqual(testo_pr.titolo_scopo("SCOPO: Leggere i dati salvati dall'app", "x"), "Per: leggere i dati salvati dall'app")
        self.assertEqual(testo_pr.titolo_scopo("Prepara una funzione che legge un testo JSON", "ripiego"), "ripiego")

    def test_cosa_cambia_parte_dallo_scopo(self):
        cosa = testo_pr.cosa_breve("SCOPO: leggere i dati salvati dall'app\nPrepara una funzione che legge un testo JSON e lo salva.")
        self.assertTrue(cosa.startswith("A cosa serve: leggere i dati salvati dall'app."))

    def test_etichette_senza_espressioni_regolari(self):
        """Stesse righe di prima (maiuscole e spazi attorno ai due punti indifferenti), ma lette senza regex (Sonar S8786)."""
        self.assertEqual(testo_pr._dopo_etichetta("x\n  serve   a :  fare una cosa\ny", ("serve a",)), "fare una cosa")
        self.assertEqual(testo_pr._dopo_etichetta("PER: leggere i dati", ("scopo", "per")), "leggere i dati")
        self.assertEqual(testo_pr._dopo_etichetta("SCOPO:   \naltro", ("scopo",)), "")
        self.assertEqual(testo_pr._dopo_etichetta("Perché: no\nsenza due punti", ("per",)), "")
        self.assertEqual(testo_pr._dopo_etichetta("", ("per",)), "")
        self.assertEqual(testo_pr._dopo_etichetta(None, ("per",)), "")  # type: ignore[arg-type]

    def test_titolo_pubblico_senza_per_doppio(self):
        self.assertEqual(titoli_pubblici.per_lavoro("Per: leggere i dati salvati dall'app"),
                         "Verde per: leggere i dati salvati dall'app")


if __name__ == "__main__":
    unittest.main()
