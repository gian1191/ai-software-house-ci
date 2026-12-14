"""Test per tools.pulizia_runs."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_runs as pr


class TestCartelleDaTogliere(unittest.TestCase):
    def setUp(self):
        self.rami_esistenti = {"main", "ai-house/Ai-Software-House-20261115-100000", "feature/x"}
        self.worktree_registrati = {"Ai-Software-House-20261114-120000"}

    def test_ultime_10_non_si_toccano_anche_se_vecchie(self):
        # 12 cartelle, tutte vecchie (100 ore), ma le ultime 10 si tengono
        cartelle = [
            (f"Ai-Software-House-202611{i:02d}10-100000", 100.0)
            for i in range(1, 13)
        ]
        # Le ultime 10 (indici 2-11) non devono essere toccate
        # Solo le prime 2 (indici 0,1) sono candidate
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati)
        # Nessuna deve essere tolta perché i rami delle ultime 10 non contano,
        # ma le prime 2 non hanno ramo e non hanno worktree -> dovrebbero essere tolte
        # Aspetta: la funzione ordina per nome e tiene gli ultimi 10
        # I nomi sono ordinati lessicograficamente, quindi 20261101... < 20261102... < ...
        # Le ultime 10 sono 20261103... attraverso 20261112...
        # Le prime 2 (20261101, 20261102) dovrebbero essere tolte
        self.assertEqual(len(da_togliere), 2)
        self.assertIn("Ai-Software-House-2026110110-100000", da_togliere)
        self.assertIn("Ai-Software-House-2026110210-100000", da_togliere)

    def test_cartella_vecchia_con_ramo_esistente_non_si_toglie(self):
        # Cartella vecchia (100h), ma il ramo esiste
        cartelle = [
            ("Ai-Software-House-20261115-100000", 100.0),  # ramo esiste
            ("Ai-Software-House-20261114-100000", 100.0),  # ramo non esiste
        ]
        # Solo la seconda dovrebbe essere tolta (la prima ha ramo)
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati, tieni=0)
        self.assertEqual(da_togliere, ["Ai-Software-House-20261114-100000"])

    def test_cartella_con_worktree_registrato_non_si_toglie(self):
        # Cartella vecchia, senza ramo, ma con worktree registrato
        cartelle = [
            ("Ai-Software-House-20261114-120000", 100.0),  # worktree registrato
            ("Ai-Software-House-20261113-100000", 100.0),  # niente worktree
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati, tieni=0)
        self.assertEqual(da_togliere, ["Ai-Software-House-20261113-100000"])

    def test_cartella_vecchia_senza_ramo_senza_worktree_si_toglie(self):
        # Cartella vecchia (100h), nessun ramo, nessun worktree
        cartelle = [
            ("Ai-Software-House-20261110-100000", 100.0),
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati, tieni=0)
        self.assertEqual(da_togliere, ["Ai-Software-House-20261110-100000"])

    def test_cartella_giovane_non_si_toglie(self):
        # Cartella giovane (24h < 48h)
        cartelle = [
            ("Ai-Software-House-20261110-100000", 24.0),
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati, tieni=0)
        self.assertEqual(da_togliere, [])

    def test_nome_non_prefisso_non_si_toglie_mai(self):
        # Nomi che non iniziano con "Ai-Software-House-"
        cartelle = [
            ("cotti-ordini", 100.0),
            ("log", 100.0),
            ("stato-20261110.md", 100.0),
            ("Ai-Software-House-20261110-100000", 100.0),  # questo sì
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, self.rami_esistenti, self.worktree_registrati, tieni=0)
        # Solo l'ultimo dovrebbe essere candidato (ma tieni=0, quindi se vecchio e senza ramo/worktree va tolto)
        self.assertEqual(da_togliere, ["Ai-Software-House-20261110-100000"])

    def test_tieni_default_10(self):
        # Con tieni=10 (default), 11 cartelle vecchie -> solo la prima tolta
        cartelle = [
            (f"Ai-Software-House-202611{i:02d}10-100000", 100.0)
            for i in range(1, 12)
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, set(), set(), tieni=10)
        self.assertEqual(len(da_togliere), 1)
        self.assertEqual(da_togliere[0], "Ai-Software-House-2026110110-100000")

    def test_eta_minima_personalizzata(self):
        # Con eta_minima_ore=24, cartella di 30h viene tolta
        cartelle = [
            ("Ai-Software-House-20261110-100000", 30.0),
        ]
        da_togliere = pr.cartelle_da_togliere(cartelle, set(), set(), tieni=0, eta_minima_ore=24.0)
        self.assertEqual(da_togliere, ["Ai-Software-House-20261110-100000"])

        # Con eta_minima_ore=48 (default), cartella di 30h NON viene tolta
        da_togliere2 = pr.cartelle_da_togliere(cartelle, set(), set(), tieni=0, eta_minima_ore=48.0)
        self.assertEqual(da_togliere2, [])


class ScorteDeiPacchettiTest(unittest.TestCase):
    """K64: tolta o pulita una sessione, non resta nessuna scorta dei pacchetti (*.scorta-pacchetti)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.runs = self.root / "runs"
        for toppa in (mock.patch.object(pr, "_get_git_root", return_value=self.root),
                      mock.patch.object(pr.pa, "registra")):
            self.registra = toppa.start()
            self.addCleanup(toppa.stop)

    def sessione(self, nome, con_lavoro=True):
        cartella = self.runs / nome
        if con_lavoro:
            (cartella / "worktree").mkdir(parents=True)
        scorta = cartella / "worktree.scorta-pacchetti"
        (scorta / "pip").mkdir(parents=True)
        (scorta / "pip" / "six.whl").write_text("pacchetto")
        return cartella

    def scorte_rimaste(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*.scorta-pacchetti"))

    def test_tolta_la_sessione_non_resta_nessuna_scorta(self):
        self.sessione("Ai-Software-House-20261101-100000")
        righe = pr.esegui_runs(["Ai-Software-House-20261101-100000"], self.root, lambda _m: None)
        self.assertEqual(self.scorte_rimaste(), [])
        self.assertFalse((self.runs / "Ai-Software-House-20261101-100000").exists())
        self.assertTrue(any("scorta dei pacchetti" in riga for riga in righe), righe)

    def test_la_scorta_si_toglie_anche_se_la_cartella_della_sessione_resta(self):
        cartella = self.sessione("Ai-Software-House-20261101-100000")
        vero = shutil.rmtree

        def solo_le_scorte(percorso, *argomenti, **opzioni):
            if not str(percorso).endswith(".scorta-pacchetti"):
                raise OSError("occupata")
            vero(percorso, *argomenti, **opzioni)

        with mock.patch.object(pr.shutil, "rmtree", side_effect=solo_le_scorte):
            righe = pr.esegui_runs(["Ai-Software-House-20261101-100000"], self.root, lambda _m: None)
        self.assertTrue(any("Errore eliminando" in riga for riga in righe))
        self.assertTrue(cartella.is_dir())
        self.assertEqual(self.scorte_rimaste(), [])

    def test_scorta_di_un_lavoro_gia_tolto_si_butta(self):
        # La casa ha tolto la cartella di lavoro (sessione pulita) ma la sessione resta in runs/: la scorta va.
        orfana = self.sessione("Ai-Software-House-20261102-100000", con_lavoro=False)
        viva = self.sessione("Ai-Software-House-20261103-100000")
        scritte = []
        righe = pr.esegui_runs([], self.root, scritte.append)
        self.assertEqual(self.scorte_rimaste(),
                         ["runs/Ai-Software-House-20261103-100000/worktree.scorta-pacchetti"])
        self.assertTrue(orfana.is_dir())  # la sessione resta: si toglie solo la scorta
        self.assertTrue((viva / "worktree").is_dir())
        self.assertEqual(scritte, righe)
        self.assertEqual(len(righe), 1)
        self.assertIn("Ai-Software-House-20261102-100000", righe[0])
        self.registra.assert_called_once()

    def test_scorta_orfana_collegata_toglie_solo_il_collegamento(self):
        fuori = self.root / "fuori"
        fuori.mkdir()
        (fuori / "importante").write_text("da non toccare")
        (self.runs / "s1").mkdir(parents=True)
        (self.runs / "s1" / "worktree.scorta-pacchetti").symlink_to(fuori)
        pr.esegui_runs([], self.root, lambda _m: None)
        self.assertFalse(os.path.lexists(self.runs / "s1" / "worktree.scorta-pacchetti"))
        self.assertEqual((fuori / "importante").read_text(), "da non toccare")

    def test_sessione_collegata_non_si_guarda_dentro(self):
        fuori = self.root / "fuori"
        (fuori / "worktree.scorta-pacchetti").mkdir(parents=True)
        self.runs.mkdir()
        (self.runs / "s2").symlink_to(fuori)
        (self.runs / "un-file.log").write_text("x")
        self.assertEqual(pr.scorte_orfane(self.runs), [])
        self.assertTrue((fuori / "worktree.scorta-pacchetti").is_dir())

    def test_lavoro_che_e_un_collegamento_rotto_tiene_la_sua_scorta(self):
        # Ricontrollo PR 935, punto A3: un collegamento rotto con il nome del lavoro conta come «c'è».
        cartella = self.sessione("s4", con_lavoro=False)
        (cartella / "worktree").symlink_to(self.root / "non-esiste")
        self.assertEqual(pr.scorte_orfane(self.runs), [])
        self.assertEqual(pr.esegui_runs([], self.root, lambda _m: None), [])
        self.assertEqual(self.scorte_rimaste(), ["runs/s4/worktree.scorta-pacchetti"])

    def test_voce_chiamata_solo_scorta_pacchetti_non_ferma_la_pulizia(self):
        # Ricontrollo PR 935, punto A4: «.scorta-pacchetti» senza nome del lavoro non è una scorta.
        (self.runs / "s5" / ".scorta-pacchetti").mkdir(parents=True)
        orfana = self.sessione("s6", con_lavoro=False)
        righe = pr.esegui_runs([], self.root, lambda _m: None)
        self.assertEqual(len(righe), 1)
        self.assertIn("s6", righe[0])
        self.assertTrue((self.runs / "s5" / ".scorta-pacchetti").is_dir())
        self.assertFalse(os.path.lexists(orfana / "worktree.scorta-pacchetti"))

    def test_senza_runs_niente_da_fare(self):
        self.assertEqual(pr.scorte_orfane(self.runs), [])
        self.assertEqual(pr.esegui_runs([], self.root, lambda _m: None), [])
        self.registra.assert_not_called()

    def test_errore_togliendo_una_scorta_orfana_si_scrive(self):
        self.sessione("s3", con_lavoro=False)
        with mock.patch.object(pr.scarico_pacchetti, "butta_scorta", side_effect=OSError("bloccata")):
            righe = pr.esegui_runs([], self.root, lambda _m: None)
        self.assertEqual(len(righe), 2)
        self.assertIn("bloccata", righe[1])


if __name__ == "__main__":
    unittest.main()
