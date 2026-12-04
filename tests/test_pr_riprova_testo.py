"""Se «Cosa cambia» è troppo corta la casa la riscrive e la PR passa il controllo."""
import unittest

from tools import testo_pr


class PrRiprovaTestoTest(unittest.TestCase):
    def test_frase_fissa_passa_il_controllo(self):
        fissa = testo_pr.cosa_breve("", "casa_pulita/prova")
        corpo = testo_pr.corpo_pr(fissa, "Ordine della casa: prova.", "- test: **superati**")
        self.assertEqual(testo_pr.controlla_pr("Titolo breve della modifica", corpo), [])

    def test_cosa_corta_viene_rifiutata_prima_della_riprova(self):
        corpo = testo_pr.corpo_pr("Breve.", "Ordine della casa: prova.", "- test: **superati**")
        self.assertTrue(any("Cosa cambia" in d for d in testo_pr.controlla_pr("Titolo breve della modifica", corpo)))


if __name__ == "__main__":
    unittest.main()
