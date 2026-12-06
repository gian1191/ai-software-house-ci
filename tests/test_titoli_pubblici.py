import unittest

from tools import titoli_pubblici as t


class TitoliPubblici(unittest.TestCase):
    def test_lavoro_in_parole_semplici(self):
        self.assertEqual(t.per_lavoro("Messaggi Telegram semplici"), "Verde per: Messaggi Telegram semplici")

    def test_titolare_al_posto_del_nome(self):
        self.assertEqual(t.per_lavoro("Ordine di Titolare sulla fila"), "Verde per: Ordine di Titolare sulla fila")

    def test_dati_personali_danno_la_frase_generica(self):
        for frase in ("Correggi /" + "Users" + "/cartella/file", "scrivi a mario@example.com", "vedi https://x.it", "", "ab12cd34ef56ab"):
            self.assertEqual(t.per_lavoro(frase), "Verde per: un lavoro della casa", frase)

    def test_frase_lunga_accorciata(self):
        self.assertLessEqual(len(t.pulita("parola " * 40)), t.MASSIMO)

    def test_promozione(self):
        self.assertEqual(t.per_promozione(), "Promozione in main (automatica)")
        self.assertEqual(t.per_promozione("Fila più chiara"), "Promozione in main (automatica): Fila più chiara")
        self.assertEqual(t.per_promozione("mario@example.com"), "Promozione in main (automatica)")
