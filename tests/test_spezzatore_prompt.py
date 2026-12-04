"""Test per tools.spezzatore_prompt."""

import unittest
from tools.spezzatore_prompt import costruisci, REGOLE


class TestSpezzatorePrompt(unittest.TestCase):
    def test_contiene_nome_testo_motivo(self):
        nome = "ordine_di_prova"
        testo = "testo dell'ordine"
        motivo = "motivo della bocciatura"
        prompt = costruisci(nome, testo, motivo)
        self.assertIn(nome, prompt)
        self.assertIn(testo, prompt)
        self.assertIn(motivo, prompt)

    def test_tronca_a_massimo(self):
        nome = "ordine_lungo"
        testo = "x" * 10000
        motivo = "y" * 10000
        prompt = costruisci(nome, testo, motivo, massimo=6000)
        # Il testo e il motivo vengono troncati a 6000 caratteri ciascuno
        self.assertLessEqual(len(prompt), 6000 + 6000 + len(REGOLE) + 200)
        # Verifica che il troncamento sia effettivamente avvenuto
        self.assertNotIn("x" * 6001, prompt)
        self.assertNotIn("y" * 6001, prompt)

    def test_contiene_frase_solo_file_nuovi(self):
        prompt = costruisci("nome", "testo", "motivo")
        self.assertIn("SOLO file nuovi", prompt)


if __name__ == "__main__":
    unittest.main()
