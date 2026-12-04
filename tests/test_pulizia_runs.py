"""Test per tools.pulizia_runs."""
import unittest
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


if __name__ == "__main__":
    unittest.main()
