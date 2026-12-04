#!/usr/bin/env python3
"""Test per tools.testo_pr.titolo_con_ordine - verifica titolo e corpo PR con HOUSE_ORDINE."""
import unittest
from tools.testo_pr import titolo_con_ordine


class TestTitoloConOrdine(unittest.TestCase):
    """Test per la funzione titolo_con_ordine."""

    def test_senza_ordine_usa_titolo_pr(self):
        """Senza HOUSE_ORDINE ritorna solo il titolo pulito."""
        risultato = titolo_con_ordine(None, "SPIEGAZIONE SEMPLICE: aggiunge feature X", "ai-house/Ai-Software-House-20261114-071016")
        self.assertEqual(risultato, "aggiunge feature X")

    def test_con_ordine_e_sessione(self):
        """Con ordine e ramo con data, include ordine, sessione e titolo."""
        risultato = titolo_con_ordine(
            "chrome-iphone/4b-aggancio-tempi",
            "SPIEGAZIONE SEMPLICE: corregge il timing su iPhone",
            "ai-house/Ai-Software-House-20261114-071016"
        )
        # Ordine: "chrome iphone 4b aggancio tempi" (slash e trattini -> spazi)
        # Sessione: "20261114-071016"
        # Titolo: "corregge il timing su iPhone"
        self.assertIn("chrome iphone 4b aggancio tempi", risultato)
        self.assertIn("sessione 20261114-071016", risultato)
        self.assertIn("corregge il timing su iPhone", risultato)
        self.assertTrue(risultato.startswith("chrome iphone 4b aggancio tempi · sessione 20261114-071016 · "))

    def test_con_ordine_senza_sessione_valida(self):
        """Con ordine ma ramo senza data valida, omette la sessione."""
        risultato = titolo_con_ordine(
            "chrome-iphone/4b-aggancio-tempi",
            "Corregge il timing",
            "feature/qualcosa-senza-data"
        )
        self.assertIn("chrome iphone 4b aggancio tempi", risultato)
        self.assertNotIn("sessione", risultato)
        self.assertTrue(risultato.startswith("chrome iphone 4b aggancio tempi · "))

    def test_ordine_vuoto_comporta_come_none(self):
        """Ordine stringa vuota si comporta come None."""
        risultato = titolo_con_ordine("", "Test titolo", "ai-house/Ai-Software-House-20261114-071016")
        self.assertEqual(risultato, "Test titolo")

    def test_titolo_tronca_a_parola_intera(self):
        """Il titolo viene troncato a fine parola, mai a metà."""
        titolo_lungo = "Questo è un titolo molto lungo che supera il limite massimo consentito per la parte del titolo"
        risultato = titolo_con_ordine("ordine-breve", titolo_lungo, "ai-house/Ai-Software-House-20261114-071016", massimo=60)
        # Il prefisso "ordine breve · sessione 20261114-071016 · " è ~45 caratteri
        # Quindi restano ~15 per il titolo, che deve essere troncato a parola intera
        self.assertTrue(risultato.endswith("…") or not risultato.endswith(" "))
        self.assertNotIn("  ", risultato)  # No spazi doppi

    def test_prefisso_ordine_sempre_integrale(self):
        """Il nome dell'ordine non viene mai troncato, anche se lungo."""
        ordine_lungo = "a" * 100  # 100 caratteri
        risultato = titolo_con_ordine(ordine_lungo, "Titolo", "ai-house/Ai-Software-House-20261114-071016", massimo=50)
        # L'ordine è 100 caratteri, massimo è 50, ma l'ordine non deve essere troncato
        self.assertIn(ordine_lungo.replace("-", " "), risultato)
        # Il risultato sarà più lungo di massimo perché l'ordine ha priorità


if __name__ == "__main__":
    unittest.main()
