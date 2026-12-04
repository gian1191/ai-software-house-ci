"""Test per tools.pulizia_rami_pr_chiusa."""

import unittest
from tools.pulizia_rami_pr_chiusa import decidi_pr_chiusa, ORE_ATTESA


class TestDecidiPrChiusa(unittest.TestCase):
    """Casi di prova per la funzione decidi_pr_chiusa."""

    def test_chiusa_da_5_ore_senza_ostacoli_true(self):
        """PR chiusa da 5 ore, nessun altro ostacolo → True."""
        self.assertTrue(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_chiusa_da_1_ora_false(self):
        """PR chiusa da 1 ora (< ORE_ATTESA) → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=1.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_pr_aperta_sul_ramo_false(self):
        """PR aperta sullo stesso ramo → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=True,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_ordine_in_fila_false(self):
        """Ordine in fila che cita il ramo → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=True,
            )
        )

    def test_sessione_viva_false(self):
        """Sessione viva → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=True,
                ordine_in_fila=False,
            )
        )

    def test_ramo_main_false(self):
        """Ramo main (o master/HEAD) → False."""
        for ramo_protetto in ("main", "master", "HEAD"):
            with self.subTest(ramo=ramo_protetto):
                self.assertFalse(
                    decidi_pr_chiusa(
                        ramo=ramo_protetto,
                        pr_chiusa_non_unita=True,
                        ore_da_chiusura=5.0,
                        pr_aperta_sul_ramo=False,
                        sessione_viva=False,
                        ordine_in_fila=False,
                    )
                )

    def test_ramo_claude_x_false(self):
        """Ramo con prefisso non riconosciuto (claude/x) → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="claude/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_pr_unita_false(self):
        """PR unita (pr_chiusa_non_unita=False) → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=False,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_prefisso_ai_slash_true(self):
        """Prefisso 'ai/' funziona come 'ai-house/' → True."""
        self.assertTrue(
            decidi_pr_chiusa(
                ramo="ai/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=5.0,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_esattamente_ore_attesa_true(self):
        """Esattamente ORE_ATTESA ore → True (>=)."""
        self.assertTrue(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=float(ORE_ATTESA),
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )

    def test_ore_attesa_meno_epsilon_false(self):
        """ORE_ATTESA - 0.1 ore → False."""
        self.assertFalse(
            decidi_pr_chiusa(
                ramo="ai-house/feature-test",
                pr_chiusa_non_unita=True,
                ore_da_chiusura=ORE_ATTESA - 0.1,
                pr_aperta_sul_ramo=False,
                sessione_viva=False,
                ordine_in_fila=False,
            )
        )


if __name__ == "__main__":
    unittest.main()
