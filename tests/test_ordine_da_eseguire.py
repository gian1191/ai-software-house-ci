"""Test per tools/ordine_da_eseguire.py"""

import unittest
from tools.ordine_da_eseguire import da_eseguire


class TestOrdineDaEseguire(unittest.TestCase):
    """Test per la funzione da_eseguire."""

    def test_mai_eseguito(self):
        """Ordine mai eseguito -> True."""
        self.assertTrue(da_eseguire("nuovo", []))

    def test_in_corso(self):
        """Ordine avviato ma non finito -> False."""
        self.assertFalse(da_eseguire("x", ["x: avviato 2024-01-01"]))

    def test_approvato(self):
        """Ordine finito con ✅ -> False."""
        self.assertFalse(da_eseguire("x", [
            "x: avviato 2024-01-01",
            "x: finito 2024-01-01 ✅"
        ]))

    def test_warning_primo_tentativo(self):
        """Ordine finito con ⚠️ al primo tentativo -> True."""
        self.assertTrue(da_eseguire("x", [
            "x: avviato 2024-01-01",
            "x: finito 2024-01-01 ⚠️"
        ]))

    def test_warning_terzo_tentativo(self):
        """Ordine finito con ⚠️ al terzo tentativo -> False (max_tentativi=3)."""
        self.assertFalse(da_eseguire("x", [
            "x: avviato 2024-01-01",
            "x: finito 2024-01-01 ⚠️",
            "x: avviato 2024-01-02",
            "x: finito 2024-01-02 ⚠️",
            "x: avviato 2024-01-03",
            "x: finito 2024-01-03 ⚠️"
        ]))

    def test_prefisso_simile(self):
        """Nome simile non deve confondere: rilavora-pr-30 vs rilavora-pr-300."""
        self.assertTrue(da_eseguire("rilavora-pr-30", [
            "rilavora-pr-300: avviato 2024-01-01",
            "rilavora-pr-300: finito 2024-01-01 ✅"
        ]))

    def test_finito_senza_esito_vale_come_non_approvato(self):
        """Sessione interrotta: la fila scrive «finito <data> » senza verdetto; si rifà, ma non all'infinito."""
        stato = ["x: avviato 2024-01-01", "x: finito 2024-01-01 "]
        self.assertTrue(da_eseguire("x", stato))
        stato += ["x: avviato 2024-01-02", "x: finito 2024-01-02 ", "x: avviato 2024-01-03", "x: finito 2024-01-03 "]
        self.assertFalse(da_eseguire("x", stato))

    def test_saltato_dal_freno_si_rifa(self):
        """Un ordine saltato dal freno non è mai stato provato: va rifatto. Gli altri saltati no."""
        self.assertTrue(da_eseguire("y", ["y: SALTATO 2024-01-01 freno serie"]))
        self.assertFalse(da_eseguire("y", ["y: SALTATO 2024-01-01 bocciato troppe volte"]))


if __name__ == "__main__":
    unittest.main()
