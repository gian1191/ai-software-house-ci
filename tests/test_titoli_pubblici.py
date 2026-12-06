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


class DaPrPrivata(unittest.TestCase):
    def test_titolo_della_pr_senza_nome_ordine_e_sessione(self):
        from types import SimpleNamespace
        from tools import controlli_pubblici as cp
        finto = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="chrome iphone · sessione 06/12 16:36 · Funzione che legge un testo JSON\n")
        self.assertEqual(cp.oggetto_di("ai-house/X", "sviluppo", finto), "Funzione che legge un testo JSON")

    def test_senza_pr_si_usa_il_commit(self):
        from types import SimpleNamespace
        from tools import controlli_pubblici as cp
        def finto(cmd, **kw):
            if cmd[0] == "gh":
                return SimpleNamespace(returncode=0, stdout="\n")
            return SimpleNamespace(returncode=0, stdout="Fila più chiara\n", stderr="")
        self.assertEqual(cp.oggetto_di("ai-house/X", "sviluppo", finto), "Fila più chiara")
