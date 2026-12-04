"""Test per il modulo duplicazione_righe."""
import unittest
from tools.duplicazione_righe import percentuale_duplicata, sopra_soglia


class TestDuplicazioneRighe(unittest.TestCase):
    def test_testo_vuoto_ritorna_zero(self):
        self.assertEqual(percentuale_duplicata(""), 0.0)
        self.assertEqual(percentuale_duplicata("   \n\n\t  "), 0.0)

    def test_testo_senza_ripetizioni_ritorna_zero(self):
        testo = "riga uno\nriga due\nriga tre\nriga quattro"
        self.assertEqual(percentuale_duplicata(testo), 0.0)

    def test_blocco_4_righe_ripetuto_due_volte_sopra_soglia(self):
        # 4 righe uniche, poi le stesse 4 righe di nuovo = 8 righe totali, 4 duplicate = 50%
        blocco = "riga A\nriga B\nriga C\nriga D"
        testo = blocco + "\n" + blocco
        self.assertEqual(percentuale_duplicata(testo), 50.0)
        self.assertTrue(sopra_soglia(testo, 3.0))

    def test_righe_ripetute_non_consecutive_per_3_ritorna_zero(self):
        # Le righe si ripetono ma non in sequenze consecutive di almeno 3
        # A e B si ripetono, ma nessuna sequenza di 3 consecutive è identica
        testo = "A\nB\nC\nA\nB\nD"
        # Sequenze di 3: (A,B,C), (B,C,A), (C,A,B), (A,B,D) - tutte diverse
        self.assertEqual(percentuale_duplicata(testo, minimo_righe=3), 0.0)

    def test_sopra_soglia_false_sotto_soglia(self):
        testo = "unica riga"
        self.assertFalse(sopra_soglia(testo, 3.0))

    def test_sequenza_esatta_minimo_3(self):
        # Esattamente 3 righe che si ripetono
        testo = "uno\ndue\ntre\nuno\ndue\ntre"
        # 6 righe totali, 3 duplicate = 50%
        self.assertEqual(percentuale_duplicata(testo, minimo_righe=3), 50.0)

    def test_minimo_righe_personalizzato(self):
        # Con minimo_righe=2, due righe consecutive che si ripetono contano
        testo = "A\nB\nA\nB"
        self.assertEqual(percentuale_duplicata(testo, minimo_righe=2), 50.0)
        # Con minimo_righe=3 non conta
        self.assertEqual(percentuale_duplicata(testo, minimo_righe=3), 0.0)


if __name__ == "__main__":
    unittest.main()
