"""Test per tools.lingua: rilevamento lingua ed estrazione frasi."""

import unittest
from tools.lingua import sembra_inglese, frase_italiana


class TestLingua(unittest.TestCase):
    def test_sembra_inglese_true(self):
        """Frase inglese con >=3 parole chiave e più inglese che italiano."""
        self.assertTrue(sembra_inglese("Let me analyze the diff and the task requirements carefully"))

    def test_sembra_inglese_false(self):
        """Frase italiana: inglese < 3 o italiano >= inglese."""
        self.assertFalse(sembra_inglese("Il Developer ha modificato due file"))

    def test_frase_italiana_vuoto_restituisce_fallback(self):
        """Testo vuoto → fallback."""
        self.assertEqual(frase_italiana("", "fallback"), "fallback")

    def test_frase_italiana_inglese_restituisce_fallback(self):
        """Testo riconosciuto come inglese → fallback."""
        testo_en = "Let me analyze the diff and the task requirements carefully"
        self.assertEqual(frase_italiana(testo_en, "fallback"), "fallback")

    def test_frase_italiana_lungo_tronca_a_n_piu_uno(self):
        """Testo italiano lungo → lunghezza <= n + 1 (per l'ellissi)."""
        testo_lungo = (
            "Questa è una frase italiana molto lunga che supera sicuramente i "
            "centodieci caratteri previsti per il test di troncamento e deve "
            "essere tagliata correttamente con i puntini di sospensione"
        )
        fallback = "fallback"
        n = 50
        result = frase_italiana(testo_lungo, fallback, n)
        self.assertLessEqual(len(result), n + 1)

    def test_frase_italiana_rimuove_markdown_e_prende_prima_frase(self):
        """Rimuove # * `, prende prima frase fino al punto."""
        self.assertEqual(frase_italiana("## Titolo. Altro", "fallback"), "Titolo")


if __name__ == "__main__":
    unittest.main()

