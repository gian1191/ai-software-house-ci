import unittest

from tools import pr_rifiuto, testo_pr

CORPO = "## Cosa cambia\nAggiunge il controllo del titolo e lo rende più chiaro per la casa.\n## Perché\nServe.\n## Test\nOk."


class TestLimiteTitoloConOrdine(unittest.TestCase):
    def test_titolo_con_ordine_lungo_passa_col_limite_largo(self):
        titolo = "telefono 2d tocco · sessione 20261130-191609 · Sul telefono i menu e i campi si toccano meglio"
        self.assertGreater(len(titolo), testo_pr.TITOLO_MAX)
        self.assertIn("titolo più lungo di 70 caratteri", testo_pr.controlla_pr(titolo, CORPO))
        self.assertEqual([], testo_pr.controlla_pr(titolo, CORPO, pr_rifiuto.TITOLO_ASSOLUTO_MAX))

    def test_limite_largo_resta_un_tetto(self):
        titolo = "a" * (pr_rifiuto.TITOLO_ASSOLUTO_MAX + 1)
        self.assertTrue(testo_pr.controlla_pr(titolo, CORPO, pr_rifiuto.TITOLO_ASSOLUTO_MAX))


if __name__ == "__main__":
    unittest.main()
