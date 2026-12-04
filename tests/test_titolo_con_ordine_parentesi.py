import unittest

from tools import pr_rifiuto, testo_pr

RAMO = "ai-house/Ai-Software-House-20261121-162916"


class TitoloConOrdineParentesiTest(unittest.TestCase):
    def test_parentesi_non_resta_aperta(self):
        titolo = testo_pr.titolo_con_ordine(
            "salute-2/controllo-codice", "errori banali nel codice (un nome mai definito, un import inutile)", RAMO)
        self.assertEqual(titolo.count("("), titolo.count(")"))
        self.assertIsNone(pr_rifiuto.motivo_rifiuto(titolo, "corpo"))

    def test_frase_lunga_senza_parentesi(self):
        titolo = testo_pr.titolo_con_ordine(
            "salute-2/controllo-codice", "una frase molto lunga senza parentesi che deve essere tagliata a fine parola", RAMO)
        self.assertTrue(titolo.endswith("…"))
        self.assertIsNone(pr_rifiuto.motivo_rifiuto(titolo, "corpo"))


if __name__ == "__main__":
    unittest.main()
