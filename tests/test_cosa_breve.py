"""«Cosa cambia» generato dalla casa: corto, in italiano, mai bocciato dal controllo della PR."""
import unittest

from tools import testo_pr


class CosaBreveTest(unittest.TestCase):
    def test_compito_italiano_lungo_si_taglia(self):
        compito = "\n".join(f"Riga {i}: il codice della pagina non è ancora stato sistemato per la lista." for i in range(80))
        cosa = testo_pr.cosa_breve(compito)
        self.assertLessEqual(len(cosa.splitlines()), testo_pr.COSA_RIGHE)
        self.assertLessEqual(len(cosa), testo_pr.COSA_CARATTERI)

    def test_compito_inglese_diventa_frase_italiana(self):
        cosa = testo_pr.cosa_breve("Translate all the strings of the settings screen into English and add keys.", "traduzioni/trad-2b")
        self.assertIn("traduzioni trad 2b", cosa)
        self.assertTrue(testo_pr.sembra_italiano(cosa))
        self.assertGreaterEqual(len(cosa), testo_pr.COSA_MIN)

    def test_pr_completa_passa_il_controllo(self):
        cosa = testo_pr.cosa_breve("\n".join(["English text only here"] * 100), "trad-2b")
        corpo = testo_pr.corpo_pr(cosa, "Ordine della casa: trad-2b.", "- test: **superati**", "riga\n" * 40)
        self.assertEqual(testo_pr.controlla_pr("Titolo breve della modifica", corpo), [])

    def test_vuoto(self):
        self.assertTrue(testo_pr.sembra_italiano(testo_pr.cosa_breve("")))


if __name__ == "__main__":
    unittest.main()
