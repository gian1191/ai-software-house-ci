import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import notifica_esito, notifica_mac, promozione_avviso, sonar_segnalazioni, telegram_testi

OK = "promosso in main: 14cd18b3aa (30 files changed)"
NO = "promozione NON fatta, main resta com'è: CI rossa su 12 prove"


class MainFermoPerSonarTest(unittest.TestCase):
    """O30: per un blocco di Sonar arriva un avviso solo, «main fermo per Sonar», anche se il giro lo rivede cento volte."""

    ROSSO = ("sviluppo porta 5 segnalazioni nuove e 0 punti di sicurezza da rivedere su Sonar: correggili "
             "(tools/x.py:1 python:S8786)")
    ATTESA = "i controlli sul repo copia pubblico non sono ancora finiti (CI della copia IN CORSO): riprova tra poco"

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.radice = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)
        self.inviati = []

    def esegui(self, comando, **opzioni):
        self.inviati.append(notifica_mac.titolo_e_testo(comando))

    def giro(self, motivo):
        """Un giro di promozione ferma, nell'ordine vero: prima la lettura di Sonar, poi l'avviso della promozione."""
        sonar_segnalazioni.dopo_lettura(motivo, self.radice,
                                        lambda titolo, testo: notifica_esito.manda(titolo, testo, self.esegui))
        promozione_avviso.manda(f"promozione NON fatta, main resta com'è: {motivo}", [], self.radice, self.esegui,
                                radice=self.radice)

    def test_un_avviso_solo_per_blocco(self):
        self.giro(self.ROSSO)
        (titolo, testo), = self.inviati
        self.assertIn("main fermo per Sonar", titolo)
        self.assertTrue(titolo.startswith("NON pubblicato"))
        self.giro(self.ROSSO)
        self.giro(self.ROSSO.replace("5 segnalazioni", "3 segnalazioni").replace("x.py", "y.py"))
        self.assertEqual(len(self.inviati), 1)

    def test_le_attese_in_mezzo_non_fanno_ripetere(self):
        for motivo in (self.ROSSO, self.ATTESA, None, self.ROSSO, self.ATTESA, self.ROSSO):
            if motivo == self.ATTESA:
                promozione_avviso.manda(f"promozione NON fatta, main resta com'è: {motivo}", [], self.radice,
                                        self.esegui, radice=self.radice)
            elif motivo:
                self.giro(motivo)
        titoli = [titolo for titolo, _ in self.inviati]
        self.assertEqual(sum("fermo per Sonar" in t for t in titoli), 1, titoli)
        self.assertEqual(sum(t.startswith("In attesa") for t in titoli), 1, titoli)

    def test_blocco_nuovo_dopo_lo_sblocco_si_ridice(self):
        self.giro(self.ROSSO)
        sonar_segnalazioni.dopo_lettura(None, self.radice)
        self.giro(self.ROSSO)  # stesso testo di prima, ma è un blocco nuovo
        self.assertEqual(len(self.inviati), 2)

    def test_anche_righe_scoperte_e_copertura_bassa_dicono_main_fermo_una_volta(self):
        casi = (("sviluppo ha 61 righe nuove scoperte da nessuna prova: a.py:1. Aggiungi le prove, poi si promuove",
                 "sviluppo ha 3 righe nuove scoperte da nessuna prova: b.py:9. Aggiungi le prove, poi si promuove"),
                ("la copertura di sviluppo (99.10%) è più bassa di quella di main (100.00%): aggiungi i test mancanti",
                 "la copertura di sviluppo (98.00%) è più bassa di quella di main (99.00%): aggiungi i test mancanti"))
        for primo, dopo in casi:
            with self.subTest(primo=primo):
                self.inviati.clear()
                self.giro(primo)
                promozione_avviso.manda(f"promozione NON fatta, main resta com'è: {self.ATTESA}", [], self.radice,
                                        self.esegui, radice=self.radice)
                self.giro(dopo)
                titoli = [titolo for titolo, _ in self.inviati]
                self.assertEqual(sum("main fermo per Sonar" in t for t in titoli), 1, titoli)
                self.assertEqual(len(titoli), 2, titoli)
                promozione_avviso.manda("promosso in main: 14cd18b3aa", [], self.radice, self.esegui, radice=self.radice)
                self.inviati.clear()
                self.giro(dopo)  # dopo una pubblicazione riuscita è un blocco nuovo
                self.assertEqual(len(self.inviati), 1)
                promozione_avviso.manda("promosso in main: 14cd18b3aa", [], self.radice, self.esegui, radice=self.radice)

    def test_se_nessuno_ha_scritto_il_blocco_avvisa_la_promozione(self):
        promozione_avviso.manda(f"promozione NON fatta, main resta com'è: {self.ROSSO}", [], self.radice,
                                self.esegui, radice=self.radice)
        (titolo, _), = self.inviati
        self.assertIn("main fermo per Sonar", titolo)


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
