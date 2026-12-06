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
        self.assertEqual(r, ["Il lavoro «sonar hook» è stato pubblicato su sviluppo", "Esito: riuscito (commit 6be504a8)", t.NIENTE])

    def test_land_fallito(self):
        r = self.righe("Casa: land main", "Land x NON pubblicato: test falliti")
        self.assertEqual(len(r), 3)
        self.assertIn("NON riuscito. Motivo: test falliti", r[1])

    def test_promozione(self):
        r = self.righe("Casa: promozione", "✅ Promozione riuscita: in main ora c'è 65e17bc9. Entra: a; b")
        self.assertEqual(r, ["Promozione in main fatta: entra a; b", "Esito: riuscito (commit 65e17bc9)", t.NIENTE])
        r = self.righe("Casa: promozione", "❌ Promozione non fatta, main resta com'è: Sonar")
        self.assertIn("NON riuscito", r[1])

    def test_promozione_in_attesa_non_e_un_fallimento(self):
        r = self.righe("Casa: promozione", "❌ Promozione non fatta, main resta com'è: CI della copia IN CORSO: https://x.it/run/1): riprova tra poco")
        self.assertNotIn("NON riuscito", r[1])
        self.assertIn("in attesa", r[1])
        self.assertNotIn("http", "\n".join(r))
        self.assertNotIn("riprova tra poco", "\n".join(r))

    def test_promozione_lunga_non_e_tagliata(self):
        voci = "; ".join(f"lavoro numero {n} con un titolo lungo abbastanza" for n in range(1, 11))
        r = self.righe("Casa: promozione", f"✅ Promozione riuscita: in main ora c'è 65e17bc9. Entra: {voci}")
        self.assertTrue(r[0].endswith("titolo lungo abbastanza"))
        self.assertNotIn("…", r[0])

    def test_sviluppo_sonar_e_pubblicazione(self):
        self.assertIn("pronto", self.righe("Sviluppo verde", "abcdef12: ok")[0])
        self.assertIn("NON pronto", self.righe("Sviluppo non promuovibile", "abcdef12: no")[1])
        self.assertIn("Sonar", self.righe("Casa: Sonar blocca la promozione", "x")[0])
        r = self.righe("Pubblicato in main", "File cambiati: 2. In main ora c'è abcdef12: titolo")
        self.assertEqual(r[0], "Pubblicato in main: titolo")

    def test_generico_e_gia_semplice(self):
        self.assertIn("in attesa di te", self.righe("T", "serve il tuo sì")[1])
        self.assertIn("NON riuscito", self.righe("T", "è fallito")[1])
        self.assertEqual(self.righe("T", "tutto bene")[1], "Esito: riuscito")
        prima, resto = t.semplifica("x", "Esito: riuscito\\nCosa devi fare tu: niente")
        self.assertEqual((prima, resto), ("x", "Esito: riuscito\nCosa devi fare tu: niente"))
        prima, resto = t.semplifica("x", "Titolo\\nEsito: riuscito\\nCosa devi fare tu: niente")
        self.assertEqual(prima, "Titolo")

    def test_messaggio_e_testi_lunghi(self):
        self.assertTrue(t.messaggio("✅", "T", "ok").startswith("✅ ok\n"))
        self.assertTrue(len(t.semplifica("T", "a" * 500)[0]) <= t.MAX_RIGA)
        self.assertIsNone(t._land("altro"))
        self.assertIsNone(t._land("Land x boh"))
        self.assertIsNone(t._promozione("altro"))
        self.assertIsNone(t._sviluppo("T", "x"))
        self.assertIsNone(t._sonar("T"))
        self.assertIsNone(t._pubblicazione_main("T", "x"))
        self.assertEqual(t._commit_in("niente"), "")


class ProveERiepilogo(unittest.TestCase):
    def test_prove_non_arrivano(self):
        for titolo in ("Casa: prova 2", "prova", "Titolo", "Casa: prova pubblicato"):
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
        self.assertIn("Cosa devi fare tu", tg.testo_telegram("✅", "Casa: land sviluppo", "Land a pubblicato su sviluppo: abcdef12"))


if __name__ == "__main__":
    unittest.main()
