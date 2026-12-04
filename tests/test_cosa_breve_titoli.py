"""Un riassunto che comincia con titoli markdown non deve lasciare «Cosa cambia» vuota."""
import unittest

from tools import testo_pr

RIASSUNTO = ("## Sintesi del Task di Sviluppo\n\n### Obiettivo\n"
             "La casa non deve più buttare via una sessione quando il testo della PR comincia con un titolo.")


class CosaBreveTitoliTest(unittest.TestCase):
    def test_titoli_senza_cancelletti_e_pr_accettata(self):
        cosa = testo_pr.cosa_breve(RIASSUNTO, "casa_pulita/prova")
        self.assertNotIn("#", cosa)
        self.assertIn("Sintesi del Task di Sviluppo", cosa)
        corpo = testo_pr.corpo_pr(cosa, "Ordine della casa: prova.", "- test: **superati**")
        self.assertEqual(testo_pr.controlla_pr("Titolo breve della modifica", corpo), [])


if __name__ == "__main__":
    unittest.main()
