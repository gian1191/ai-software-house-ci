import unittest

from tools import research


class TestSezioneCasa(unittest.TestCase):
    def test_la_sezione_riceve_inventario_e_rapporto(self):
        viste = []

        def ask(messages, **kw):
            viste.append(messages)
            return "Già presente: humanizer"

        testo = research._sezione_casa("domanda", "Idea: scrivere meglio i testi", ask)
        self.assertEqual(testo, "Già presente: humanizer")
        contenuto = viste[0][1]["content"]
        self.assertIn("humanizer", contenuto)       # dall'inventario vero
        self.assertIn("scrivere meglio i testi", contenuto)  # dal rapporto

    def test_se_il_modello_fallisce_la_sezione_e_vuota(self):
        def ask(messages, **kw):
            raise RuntimeError("giù")

        self.assertEqual(research._sezione_casa("d", "r", ask), "")


if __name__ == "__main__":
    unittest.main()
