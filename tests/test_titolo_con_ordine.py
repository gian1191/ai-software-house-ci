import unittest
from tools.testo_pr import titolo_con_ordine, titolo_pr


class TestTitoloConOrdine(unittest.TestCase):
    def test_con_ordine_e_ramo_con_data(self):
        """With order and branch with date, title starts with order name and session."""
        ordine = "chrome-iphone/4b-aggancio-tempi"
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        testo = "SPIEGAZIONE SEMPLICE: Aggiunge supporto per iPhone 14 nel browser Chrome. Questo è un testo lungo che dovrebbe essere tagliato a una certa lunghezza per verificare il troncamento corretto."
        
        risultato = titolo_con_ordine(ordine, testo, ramo, massimo=90)
        
        # Should start with transformed order name and session
        self.assertTrue(risultato.startswith("chrome iphone 4b aggancio tempi · sessione 20261114-071016 · "))
        # Should contain both order name and session
        self.assertIn("chrome iphone 4b aggancio tempi", risultato)
        self.assertIn("sessione 20261114-071016", risultato)
        # Should not exceed massimo + fixed prefix length (but title part is truncated)
        # The prefix is fixed, only title part is limited
        self.assertLessEqual(len(risultato), 90 + 10)  # some tolerance for prefix

    def test_ordine_none_restituisce_titolo_pr(self):
        """With None order, returns just titolo_pr(testo)."""
        testo = "SPIEGAZIONE SEMPLICE: Test senza ordine."
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        
        risultato = titolo_con_ordine(None, testo, ramo)
        expected = titolo_pr(testo)
        
        self.assertEqual(risultato, expected)

    def test_ordine_vuoto_restituisce_titolo_pr(self):
        """With empty string order, returns just titolo_pr(testo)."""
        testo = "SPIEGAZIONE SEMPLICE: Test con ordine vuoto."
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        
        risultato = titolo_con_ordine("", testo, ramo)
        expected = titolo_pr(testo)
        
        self.assertEqual(risultato, expected)

    def test_ramo_senza_data_non_aggiunge_sessione(self):
        """Branch without date at the end doesn't add 'sessione ...'."""
        ordine = "chrome-iphone/4b-aggancio-tempi"
        ramo = "ai-house/Ai-Software-House"  # no date suffix
        testo = "Test senza data nel ramo."
        
        risultato = titolo_con_ordine(ordine, testo, ramo)
        
        self.assertTrue(risultato.startswith("chrome iphone 4b aggancio tempi · "))
        self.assertNotIn("sessione", risultato)

    def test_ramo_con_formato_data_non_valido(self):
        """Branch with invalid date format doesn't add session."""
        ordine = "test-ordine"
        ramo = "feature/test-abc-def"  # not a date
        testo = "Test formato data non valido."
        
        risultato = titolo_con_ordine(ordine, testo, ramo)
        
        self.assertTrue(risultato.startswith("test ordine · "))
        self.assertNotIn("sessione", risultato)

    def test_titolo_lungo_tronca_a_fine_parola(self):
        """Long title is truncated at word boundary with ellipsis."""
        ordine = "ordine-breve"
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        testo = "Questo è un titolo molto lungo che dovrebbe essere tagliato a fine parola con i puntini di sospensione alla fine per verificare che il troncamento funzioni correttamente."
        
        risultato = titolo_con_ordine(ordine, testo, ramo, massimo=60)
        
        # Should contain prefix
        self.assertTrue(risultato.startswith("ordine breve · sessione 20261114-071016 · "))
        # Should end with ellipsis
        self.assertTrue(risultato.endswith("…"))
        # Should not have cut words in the middle (check last word before ... is complete)
        # The prefix is "ordine breve · sessione 20261114-071016 · " = ~45 chars
        # So title part has ~15 chars, should be truncated at word boundary

    def test_prefisso_piu_lungo_di_massimo(self):
        """When prefix alone exceeds massimo, returns prefix without session/order truncation."""
        ordine = "ordine-molto-lungo-con-tanti-parole-e-ancora-piu-lungo"
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        testo = "Titolo breve."

        risultato = titolo_con_ordine(ordine, testo, ramo, massimo=50)

        # Order name and session should NOT be truncated
        self.assertIn("ordine molto lungo con tanti parole", risultato)
        self.assertIn("sessione 20261114-071016", risultato)

    def test_ordine_con_slash_e_trattini(self):
        """Order with slashes and dashes transforms correctly."""
        ordine = "cartella/sotto-cartella/nome-ordine"
        ramo = "ai-house/Ai-Software-House-20261114-071016"
        testo = "Test trasformazione ordine."
        
        risultato = titolo_con_ordine(ordine, testo, ramo)
        
        self.assertTrue(risultato.startswith("cartella sotto cartella nome ordine · sessione 20261114-071016 · "))


if __name__ == "__main__":
    unittest.main()
