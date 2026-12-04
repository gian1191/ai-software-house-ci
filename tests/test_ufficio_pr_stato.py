"""Test per tools/ufficio_pr_stato.py"""

import unittest
from tools import ufficio_pr_stato


class UfficioPrStatoTest(unittest.TestCase):
    def test_rilavoro_in_corso(self):
        """Riga 'rilavora-pr-5: avviato ...' senza 'finito' -> 'rilavoro in corso'."""
        righe_stato = ["rilavora-pr-5: avviato 2026-11-17 20:17:38"]
        righe_fila = []
        self.assertEqual(
            ufficio_pr_stato.stato_pr(5, righe_stato, righe_fila),
            "rilavoro in corso"
        )

    def test_rilavoro_approvato(self):
        """'finito ... ✅ approvato dopo 2 cicli' -> 'rilavoro approvato: la vecchia PR si può chiudere'."""
        righe_stato = ["rilavora-pr-5: finito 2026-11-17 20:54:16 ✅ approvato dopo 2 cicli (sessione 'X')"]
        righe_fila = []
        self.assertEqual(
            ufficio_pr_stato.stato_pr(5, righe_stato, righe_fila),
            "rilavoro approvato: la vecchia PR si può chiudere"
        )

    def test_rilavoro_non_approvato(self):
        """'finito ... ⚠️ non approvato entro i cicli massimi' -> 'rilavoro non approvato'."""
        righe_stato = ["rilavora-pr-5: finito 2026-11-18 02:06:52 ⚠️ non approvato entro i cicli massimi dopo 8 cicli (sessione 'X')"]
        righe_fila = []
        self.assertEqual(
            ufficio_pr_stato.stato_pr(5, righe_stato, righe_fila),
            "rilavoro non approvato"
        )

    def test_da_rilavorare(self):
        """Nessuna riga di stato ma 'rilavora-pr-5.txt' attivo in fila -> 'da rilavorare'."""
        righe_stato = []
        righe_fila = ["rilavora-pr-5.txt"]
        self.assertEqual(
            ufficio_pr_stato.stato_pr(5, righe_stato, righe_fila),
            "da rilavorare"
        )

    def test_in_attesa_riga_commentata(self):
        """La riga in fila con '#' davanti non conta -> 'in attesa'."""
        righe_stato = []
        righe_fila = ["# rilavora-pr-5.txt (sostituito...)"]
        self.assertEqual(
            ufficio_pr_stato.stato_pr(5, righe_stato, righe_fila),
            "in attesa"
        )

    def test_stati_ignora_senza_numero_intero(self):
        """stati() ignora le voci senza 'numero' intero."""
        elenco_pr = [
            {"numero": 5, "title": "PR 5"},
            {"numero": "non-un-intero", "title": "PR strana"},
            {"title": "PR senza numero"},
            {"numero": 10, "title": "PR 10"},
        ]
        righe_stato = [
            "rilavora-pr-5: avviato 2026-11-17 20:17:38",
            "rilavora-pr-10: finito 2026-11-17 20:54:16 ✅ approvato dopo 1 cicli"
        ]
        righe_fila = []
        risultato = ufficio_pr_stato.stati(elenco_pr, righe_stato, righe_fila)
        self.assertEqual(risultato, {
            5: "rilavoro in corso",
            10: "rilavoro approvato: la vecchia PR si può chiudere"
        })


if __name__ == "__main__":
    unittest.main()
