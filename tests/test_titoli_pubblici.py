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

    def test_frase_lunga_accorciata_senza_puntini_ne_parole_spezzate(self):
        riga = t.pulita("parola " * 40)
        self.assertLessEqual(len(riga), t.MASSIMO)
        self.assertNotIn("…", riga)
        self.assertTrue(riga.endswith("parola"))

    def test_frase_gia_troncata_con_puntini_torna_intera(self):
        riga = t.pulita("prepariamo una piccola funzione che legge un testo JSON di…")
        self.assertEqual(riga, "prepariamo una piccola funzione che legge un testo JSON")
        self.assertNotIn("…", riga)

    def test_taglio_a_una_pausa_naturale(self):
        riga = t.pulita("La fila ora spiega perché un ordine si ferma, " + "e poi riparte da sola dopo il controllo " * 3)
        self.assertTrue(riga.endswith(("ferma", "controllo")))
        self.assertNotIn("…", riga)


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


class SenzaGhNeGit(unittest.TestCase):
    def test_gh_assente_o_in_errore_non_dà_titolo(self):
        from types import SimpleNamespace
        from tools import controlli_pubblici as cp
        def senza_gh(cmd, **kw):
            raise FileNotFoundError("gh")
        self.assertEqual(cp.titolo_pr_privata("ai-house/X", senza_gh), "")
        self.assertEqual(cp.oggetto_di("ai-house/X", "", senza_gh), "")
        fallito = lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="x", stderr="")
        self.assertEqual(cp.titolo_pr_privata("ai-house/X", fallito), "")


class ControlloDelloScanner(unittest.TestCase):
    """K81: anche qui le regole fisse dello scanner della copia pubblica (i valori finti sono scritti a pezzi)."""

    def test_casi_dello_scanner_danno_la_frase_generica(self):
        for frase in ("Per: chiamare il +39 333 " + "1234567", "Per: la posta privaterela" + "y nuova",
                      "Per: il computer studio-mac" + "book.local", "Per: la scheda aa:bb:cc:" + "dd:ee:ff"):
            self.assertEqual(t.pulita(frase), "", frase)
            self.assertEqual(t.per_lavoro(frase), "Verde per: un lavoro della casa", frase)

    def test_frase_pulita_resta_uguale(self):
        self.assertEqual(t.pulita("Per: leggere i dati salvati dall'app"), "Per: leggere i dati salvati dall'app")
