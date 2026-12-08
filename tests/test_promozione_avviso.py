import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import notifica_mac, promozione_avviso

OK = "promosso in main: 14cd18b3aa (30 files changed)"
NO = "promozione NON fatta, main resta com'è: CI rossa su 12 prove"


class PromozioneAvvisoTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cartella = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)
        self.inviati = []

    def manda(self, esito, titoli=(), cartella=None):
        promozione_avviso.manda(esito, list(titoli), cartella or self.cartella,
                                lambda c, **o: self.inviati.append(notifica_mac.titolo_e_testo(c)))

    def test_riuscita_dice_cosa_entra(self):
        self.manda(OK, [f"Lavoro {n} (#{n})" for n in range(1, 8)])
        (titolo, testo), = self.inviati
        self.assertTrue(titolo.startswith("Pubblicato in main: Lavoro 1;"))
        self.assertEqual(testo, "La promozione è finita\\nTu: niente")
        self.assertNotIn("(#", titolo)

    def test_numero_pr_tolto_solo_in_fondo(self):
        self.assertEqual(promozione_avviso.voci(["Fix (#12)  ", "Caso (#3) interno", "Lungo " + " " * 5000 + "x"])[:2],
                         ["Fix", "Caso (#3) interno"])

    def test_riuscita_senza_elenco(self):
        self.manda(OK)
        self.assertNotIn("Entra", self.inviati[0][1])

    def test_voce_lunga_e_doppioni(self):
        self.assertEqual(promozione_avviso.voci(["a" * 200, "a" * 200, "b."]) [1], "b")
        self.assertTrue(promozione_avviso.voci(["a" * 200])[0].endswith("…"))

    def test_troppe_voci_finiscono_con_piu_altri(self):
        """Ordine S15: oltre il tetto l'elenco si ferma e l'ultima riga dice quante voci restano fuori."""
        tetto = promozione_avviso.MAX_RIGHE
        elenco = promozione_avviso.voci([f"lavoro {n}" for n in range(tetto + 3)])
        self.assertEqual(len(elenco), tetto + 1)
        self.assertEqual(elenco[:tetto], [f"lavoro {n}" for n in range(tetto)])
        self.assertEqual(elenco[-1], "+ altri 3")

    def test_fallita_avvisa_una_volta_finche_il_motivo_non_cambia(self):
        self.manda(NO)
        self.manda(NO.replace("12", "13"))  # cambia solo un numero: stesso motivo
        self.assertEqual(len(self.inviati), 1)
        self.assertEqual(self.inviati[0][0], "NON pubblicato in main")
        self.manda("promozione NON fatta, main resta com'è: Sonar peggiorato")
        self.assertEqual(len(self.inviati), 2)

    def test_dopo_una_riuscita_lo_stesso_errore_torna_a_essere_detto(self):
        self.manda(NO)
        self.manda(OK)
        self.manda(NO)
        self.assertEqual(len(self.inviati), 3)

    def test_storico_tiene_le_ultime_dieci(self):
        for n in range(12):
            self.manda(f"promosso in main: {n:08x} (1 file)")
        righe = (self.cartella / "promozioni.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(righe), 10)
        self.assertIn("0000000b", righe[-1])

    def test_errore_di_scrittura_non_solleva(self):
        file = self.cartella / "f"
        file.write_text("x")
        self.manda(OK, cartella=file / "sotto")  # la cartella non si può creare

    def test_dentro_le_prove_senza_cartella_non_scrive_niente(self):
        with mock.patch.object(promozione_avviso, "CARTELLA", self.cartella / "vera"):
            promozione_avviso.manda(OK, [])
        self.assertFalse((self.cartella / "vera").exists())


if __name__ == "__main__":
    unittest.main()
