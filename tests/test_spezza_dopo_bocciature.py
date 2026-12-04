"""Test per tools/spezza_dopo_bocciature.py"""

import unittest
from tools.spezza_dopo_bocciature import da_spezzare, azione


class TestSpezzaDopoBocciature(unittest.TestCase):
    """Test per le funzioni da_spezzare e azione."""

    def test_da_spezzare_nessuna_riga(self):
        """Nessuna riga per l'ordine -> False."""
        self.assertFalse(da_spezzare("nuovo", []))

    def test_da_spezzare_una_bocciatura(self):
        """Una sola bocciatura -> False (soglia default 2)."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
        ]
        self.assertFalse(da_spezzare("ordine-1", righe))

    def test_da_spezzare_due_bocciature(self):
        """Due bocciature -> True."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 11:00:00 ⚠️ non approvato",
        ]
        self.assertTrue(da_spezzare("ordine-1", righe))

    def test_da_spezzare_tres_bocciature(self):
        """Tre bocciature -> True."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 11:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 12:00:00 ⚠️ non approvato",
        ]
        self.assertTrue(da_spezzare("ordine-1", righe))

    def test_da_spezzare_bocciature_max_personalizzato(self):
        """Soglia personalizzata bocciature_max=1."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
        ]
        self.assertTrue(da_spezzare("ordine-1", righe, bocciature_max=1))
        self.assertFalse(da_spezzare("ordine-1", righe, bocciature_max=3))

    def test_da_spezzare_nome_simile_non_confuso(self):
        """Nome simile non deve confondere: rilavora-pr-30 vs rilavora-pr-300."""
        righe = [
            "rilavora-pr-300: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "rilavora-pr-300: finito 2026-11-15 11:00:00 ⚠️ non approvato",
        ]
        # rilavora-pr-30 non deve contare le bocciature di rilavora-pr-300
        self.assertFalse(da_spezzare("rilavora-pr-30", righe))
        self.assertTrue(da_spezzare("rilavora-pr-300", righe))

    def test_da_spezzare_solo_righe_finite_non_approvate(self):
        """Conta solo righe con 'finito' e 'non approvato', ignora altre."""
        righe = [
            "ordine-1: avviato 2026-11-15 10:00:00",
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "ordine-1: in corso 2026-11-15 11:00:00",
            "ordine-1: finito 2026-11-15 12:00:00 ✅ approvata",
        ]
        # Solo una riga con 'finito ... non approvato'
        self.assertFalse(da_spezzare("ordine-1", righe))

    # --- Test per azione() ---

    def test_azione_mai_eseguito(self):
        """Ordine mai eseguito -> 'esegui'."""
        self.assertEqual(azione("nuovo", []), "esegui")

    def test_azione_una_bocciatura(self):
        """Una bocciatura -> 'esegui' (ordine normale)."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
        ]
        self.assertEqual(azione("ordine-1", righe), "esegui")

    def test_azione_due_bocciature(self):
        """Due bocciature -> 'spezza'."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 11:00:00 ⚠️ non approvato",
        ]
        self.assertEqual(azione("ordine-1", righe), "spezza")

    def test_azione_due_bocciature_poi_approvato(self):
        """Due bocciature ma ultima riga è ✅ -> 'esegui'."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 11:00:00 ⚠️ non approvato",
            "ordine-1: finito 2026-11-15 12:00:00 ✅ approvata",
        ]
        self.assertEqual(azione("ordine-1", righe), "esegui")

    def test_azione_rilavora_pr_prima_bocciatura(self):
        """rilavora-pr-300 con una bocciatura -> 'spezza' (già alla prima)."""
        righe = [
            "rilavora-pr-300: finito 2026-11-15 10:00:00 ⚠️ non approvato",
        ]
        self.assertEqual(azione("rilavora-pr-300", righe), "spezza")

    def test_azione_rilavora_pr_senza_bocciature(self):
        """rilavora-pr-300 mai eseguito -> 'esegui'."""
        self.assertEqual(azione("rilavora-pr-300", []), "esegui")

    def test_azione_rilavora_pr_due_bocciature_piu_approvato(self):
        """rilavora-pr-300 con due bocciature poi ✅ -> 'esegui'."""
        righe = [
            "rilavora-pr-300: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "rilavora-pr-300: finito 2026-11-15 11:00:00 ⚠️ non approvato",
            "rilavora-pr-300: finito 2026-11-15 12:00:00 ✅ approvata",
        ]
        self.assertEqual(azione("rilavora-pr-300", righe), "esegui")

    def test_azione_nome_simile_non_confuso(self):
        """Nome simile non deve confondere: rilavora-pr-30 vs rilavora-pr-300."""
        righe = [
            "rilavora-pr-300: finito 2026-11-15 10:00:00 ⚠️ non approvato",
            "rilavora-pr-300: finito 2026-11-15 11:00:00 ⚠️ non approvato",
        ]
        # rilavora-pr-30 non ha bocciature, deve tornare 'esegui'
        self.assertEqual(azione("rilavora-pr-30", righe), "esegui")
        # rilavora-pr-300 ha due bocciature, deve tornare 'spezza'
        self.assertEqual(azione("rilavora-pr-300", righe), "spezza")

    def test_azione_ordine_in_corso(self):
        """Ordine avviato ma non finito -> 'esegui'."""
        righe = [
            "ordine-1: avviato 2026-11-15 10:00:00",
        ]
        self.assertEqual(azione("ordine-1", righe), "esegui")

    def test_azione_solo_approvato(self):
        """Ordine finito approvato -> 'esegui' (non serve rieseguire ma la regola dice esegui)."""
        righe = [
            "ordine-1: finito 2026-11-15 10:00:00 ✅ approvata",
        ]
        self.assertEqual(azione("ordine-1", righe), "esegui")


if __name__ == "__main__":
    unittest.main()
