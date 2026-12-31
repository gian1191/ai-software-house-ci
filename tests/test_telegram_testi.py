import importlib.util
import os
import unittest
from unittest import mock
from pathlib import Path

from tools import telegram_testi as t

VERO = Path.home() / ".house-notify" / "telegram_notifica.py"


class Righe(unittest.TestCase):
    def righe(self, titolo, testo):
        prima, resto = t.semplifica(titolo, testo)
        return [prima, *resto.split("\n")]

    def test_land_riuscito(self):
        r = self.righe("Casa: land sviluppo", "Land sonar-hook pubblicato su sviluppo: 6be504a8c1d2")
        self.assertEqual(r, ["Pubblicato: sonar hook", "Entra in main da solo", t.NIENTE])
        self.assertEqual(self.righe("x", "Land a pubblicato su main: abc")[1], "Ora è in main")

    def test_land_fallito(self):
        r = self.righe("Casa: land main", "Land x NON pubblicato: prove di regola fallite: non pubblico")
        self.assertEqual(r, ["NON pubblicato: x", "Perché: un controllo sulle regole della casa non è passato",
                             "Tu: niente, ci pensa Claude"])
        self.assertEqual(self.righe("t", "Land x NON pubblicato: boh: non pubblico")[1], "Perché: boh")

    def test_promozione(self):
        r = self.righe("Casa: promozione", "✅ Promozione riuscita: in main ora c'è 65e17bc9. Entra: a; b")
        self.assertEqual(r, ["Pubblicato in main: a; b", "La promozione è finita", t.NIENTE])
        r = self.righe("Casa: promozione", "❌ Promozione non fatta, main resta com'è: Sonar")
        self.assertEqual(r[:2], ["NON pubblicato in main", "Perché: Sonar"])

    def test_promozione_in_attesa_non_e_un_fallimento(self):
        r = self.righe("Casa: promozione", "❌ Promozione non fatta, main resta com'è: CI della copia IN CORSO: https://x.it/run/1): riprova tra poco")
        self.assertTrue(r[0].startswith("In attesa"))
        self.assertNotIn("http", "\n".join(r))
        self.assertNotIn("riprova tra poco", "\n".join(r))

    def test_promozione_lunga_non_e_tagliata(self):
        voci = "; ".join(f"lavoro numero {n} con un titolo lungo abbastanza" for n in range(1, 11))
        r = self.righe("Casa: promozione", f"✅ Promozione riuscita: in main ora c'è 65e17bc9. Entra: {voci}")
        self.assertTrue(r[0].endswith("titolo lungo abbastanza"))
        self.assertNotIn("…", r[0])

    def test_sviluppo_sonar_e_pubblicazione(self):
        self.assertIn("pronto", self.righe("Sviluppo verde", "abcdef12: ok")[0])
        self.assertTrue(self.righe("Sviluppo non promuovibile", "abcdef12: no")[0].startswith("NON pronto"))
        self.assertIn("Sonar", self.righe("Casa: Sonar blocca la promozione", "x")[0])
        r = self.righe("Pubblicato in main", "File cambiati: 2. In main ora c'è abcdef12: titolo")
        self.assertEqual(r[0], "Pubblicato in main: titolo")

    def test_avviso_libero_senza_gergo(self):
        r = self.righe("Casa: controllo cancellazioni", "NON è su sviluppo: controlli rossi. Scrivi nel thread e lo sistema Claude.")
        self.assertEqual(r, ["NON pubblicato: controllo cancellazioni", "Perché: alcuni controlli non sono passati",
                             "Tu: niente, ci pensa Claude"])
        r = self.righe("Casa: land automatico", "notifiche-canale: è su sviluppo. Arriva in main con la promozione. Tu non devi fare nulla.")
        self.assertEqual(r, ["Riuscito: notifiche canale", "è su sviluppo", t.NIENTE])

    def test_generico_e_gia_semplice(self):
        self.assertTrue(self.righe("T", "serve il tuo sì")[0].startswith("Serve te"))
        self.assertTrue(self.righe("T", "è fallito")[0].startswith("NON riuscito"))
        self.assertEqual(self.righe("T", "tutto bene")[0], "Riuscito: T")
        prima, resto = t.semplifica("x", "Esito: riuscito\\nCosa devi fare tu: niente")
        self.assertEqual((prima, resto), ("Riuscito: x", "È andata a buon fine\nTu: niente"))
        prima, resto = t.semplifica("Pubblicato: a", "Entra in main da solo\\nTu: niente")
        self.assertEqual((prima, resto), ("Pubblicato: a", "Entra in main da solo\nTu: niente"))
        self.assertEqual(t.semplifica("x", "Titolo\\nPerché: y\\nTu: niente")[0], "Titolo")

    def test_icona_non_contraddice_le_parole(self):
        self.assertTrue(t.messaggio("✅", "T", "è fallito").startswith("❌ NON riuscito"))
        self.assertTrue(t.messaggio("❌", "T", "tutto bene").startswith("✅ Riuscito"))

    def test_messaggio_e_testi_lunghi(self):
        self.assertTrue(t.messaggio("✅", "T", "ok").startswith("✅ Riuscito: T\nok\n"))
        self.assertTrue(len(t.semplifica("a" * 500, "x")[0]) <= t.MAX_RIGA)
        self.assertIsNone(t._land("altro"))
        self.assertIsNone(t._land("Land x boh"))
        self.assertIsNone(t._promozione("altro"))
        self.assertIsNone(t._sviluppo("T", "x"))
        self.assertIsNone(t._sonar("T", "x"))
        self.assertIsNone(t._pubblicazione_main("T", "x"))


class PubblicatoInMain(unittest.TestCase):
    def test_parole_rosse_nei_titoli_dei_lavori_non_sono_un_fallimento(self):
        elenco = "Promozione da sviluppo 31f62561: Per: non far cancellare per errore qualcosa che serve ancora"
        for titolo in ("Pubblicato in main", "2 pubblicazioni in main"):
            messaggio = t.messaggio("❌", titolo, elenco)
            self.assertTrue(messaggio.startswith("✅ Pubblicato in main: Promozione da sviluppo 31f62561"), messaggio)
            self.assertNotIn("NON", messaggio)

    def test_un_fallimento_vero_resta_rosso(self):
        self.assertTrue(t.messaggio("❌", "NON pubblicato in main", "errore nei controlli").startswith("❌ NON"))


class ProveERiepilogo(unittest.TestCase):
    def test_prove_non_arrivano(self):
        for titolo in ("Casa: prova 2", "prova", "Titolo", "Casa: prova pubblicato", "Riuscito: prova vera"):
            self.assertTrue(t.e_di_prova(titolo), titolo)
        self.assertFalse(t.e_di_prova("Casa: prove sulle prove"))

    def test_riepilogo_una_frase(self):
        f = t.riepilogo({"Sviluppo non promuovibile": 2, "Sviluppo verde": 1, "(doppioni uniti)": 3, "Altro": 2})
        self.assertEqual(f.count("\n"), 0)
        self.assertIn("2 controlli di sviluppo non ancora a posto", f)
        self.assertIn("1 controllo di sviluppo riuscito", f)
        self.assertNotIn("doppioni", f)
        self.assertTrue(f.endswith("Nessuna azione richiesta."))
        self.assertIn("niente di nuovo", t.riepilogo({}))
        molti = t.riepilogo({f"v{n}": 1 for n in range(7)})
        self.assertIn("altri 3", molti)

    @unittest.skipUnless(VERO.exists(), "script Telegram non installato")
    def test_script_telegram_usa_i_testi_semplici(self):
        spec = importlib.util.spec_from_file_location("tg", VERO)
        tg = importlib.util.module_from_spec(spec)
        with mock.patch.dict(os.environ, {"TELEGRAM_TESTI": str(Path(t.__file__))}):
            spec.loader.exec_module(tg)
        if not hasattr(tg, "semplici"):
            self.skipTest("script Telegram non ancora collegato")
        self.assertIn("Tu: ", tg.testo_telegram("✅", "Casa: land sviluppo", "Land a pubblicato su sviluppo: abcdef12"))


if __name__ == "__main__":
    unittest.main()
