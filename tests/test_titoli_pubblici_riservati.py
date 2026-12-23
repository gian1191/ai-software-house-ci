"""Ordine G11: un lavoro segnato «Per (riservato): …» va nella copia pubblica con il titolo generico.

Il titolo vero resta nel progetto privato; nella copia pubblica esce «Verde per: un lavoro della casa».
"""
import unittest
from types import SimpleNamespace

from tools import controlli_pubblici as cp
from tools import titoli_pubblici as t

GENERICO = "Verde per: un lavoro della casa"


class LavoroRiservato(unittest.TestCase):
    def test_il_segno_da_il_titolo_generico(self):
        self.assertEqual(t.per_lavoro("Per (riservato): chiudere la cartella .git nascosta"), GENERICO)

    def test_maiuscole_e_spazi_non_contano(self):
        for titolo in ("per (RISERVATO):  x", "PER(riservato):x", "  Per  ( Riservato ) : x", "Per (riservato): x"):
            self.assertEqual(t.per_lavoro(titolo), GENERICO, titolo)

    def test_un_titolo_normale_resta_come_oggi(self):
        self.assertEqual(t.per_lavoro("Per: leggere i dati"), "Verde per: leggere i dati")

    def test_la_parola_riservato_in_mezzo_alla_frase_non_cambia_niente(self):
        for frase in ("tenere riservato il file delle chiavi", "mostrare il file (riservato) solo a chi può",
                      "un posto riservato: la cartella delle note"):
            self.assertEqual(t.per_lavoro("Per: " + frase), "Verde per: " + frase, frase)

    def test_il_segno_vale_anche_dopo_un_pezzo_messo_davanti(self):
        """Chi unisce o annulla un lavoro mette parole davanti al titolo: il segno deve valere lo stesso."""
        for titolo in ("Unisce la PR 12: Per (riservato): chiudere la porta", "Revert «Per (riservato): chiudere la porta»",
                       "nome ordine · sessione 09/12 10:00 · Per (riservato): chiudere la porta"):
            self.assertEqual(t.per_lavoro(titolo), GENERICO, titolo)

    def test_riservato_dice_si_o_no(self):
        self.assertTrue(t.riservato("Per (riservato): x"))
        self.assertFalse(t.riservato("Per: tenere riservato un file"))
        self.assertFalse(t.riservato("Super (riservato): x"))
        self.assertFalse(t.riservato(""))
        self.assertFalse(t.riservato(None))


class AltriTestiPubblici(unittest.TestCase):
    def test_la_frase_pulita_di_un_lavoro_riservato_e_vuota(self):
        self.assertEqual(t.pulita("Per (riservato): chiudere la cartella .git nascosta"), "")

    def test_la_promozione_non_racconta_un_lavoro_riservato(self):
        self.assertEqual(t.per_promozione("Per (riservato): chiudere la cartella .git nascosta"), t.PROMOZIONE)
        self.assertEqual(t.per_promozione("Unisce la PR 12: Per (riservato): chiudere la porta"), t.PROMOZIONE)

    def test_la_promozione_di_un_lavoro_normale_resta_come_oggi(self):
        self.assertEqual(t.per_promozione("Per: leggere i dati"), t.PROMOZIONE + ": Per: leggere i dati")


class DalTitoloPrivatoAllaCopia(unittest.TestCase):
    def test_il_titolo_della_richiesta_privata_riservata_esce_generico(self):
        finto = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="chiudi git · sessione 09/12 10:00 · Per (riservato): chiudere la cartella .git nascosta\n")
        oggetto = cp.oggetto_di("ai-house/X", "sviluppo", finto)
        self.assertEqual(oggetto, "Per (riservato): chiudere la cartella .git nascosta")  # nel privato il titolo vero resta
        self.assertEqual(t.per_lavoro(oggetto), GENERICO)

    def test_senza_richiesta_vale_il_segno_nell_oggetto_del_commit(self):
        def finto(cmd, **kw):
            if cmd[0] == "gh":
                return SimpleNamespace(returncode=0, stdout="\n")
            return SimpleNamespace(returncode=0, stdout="Per (riservato): chiudere la porta\n", stderr="")
        self.assertEqual(t.per_lavoro(cp.oggetto_di("ai/x", "sviluppo", finto)), GENERICO)

    def test_per_ramo_manda_alla_copia_solo_il_titolo_generico(self):
        visti = []
        vecchi = cp.albero, cp.oggetto_di, cp.aspetta, cp.guide_mancanti
        cp.albero = lambda base, ramo=None: "a" * 40
        cp.oggetto_di = lambda ramo, base="": "Per (riservato): chiudere la cartella .git nascosta"
        cp.guide_mancanti = lambda *_: []
        cp.aspetta = lambda un_albero, ramo, attesa, titolo="", guide="": visti.append(titolo) or cp.Esito(cp.VERDE, "ok")
        try:
            self.assertEqual(cp.per_ramo("ai/x", "sviluppo").stato, cp.VERDE)
        finally:
            cp.albero, cp.oggetto_di, cp.aspetta, cp.guide_mancanti = vecchi
        self.assertEqual(visti, [GENERICO])


if __name__ == "__main__":
    unittest.main()
