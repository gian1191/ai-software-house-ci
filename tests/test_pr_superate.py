import unittest
from types import SimpleNamespace

from tools import pr_superate


def git(unione, albero, codice_unione=0):
    def esegui(comando, **opzioni):
        if comando[1] == "merge-tree":
            return SimpleNamespace(returncode=codice_unione, stdout=unione)
        return SimpleNamespace(returncode=0, stdout=albero)
    return esegui


class ContenutoInMainTest(unittest.TestCase):
    def test_albero_uguale_a_main(self):
        self.assertTrue(pr_superate.contenuto_in_main("ai-house/a", "/c", git("abc123\n", "abc123\n")))

    def test_albero_diverso(self):
        self.assertFalse(pr_superate.contenuto_in_main("ai-house/a", "/c", git("def456\n", "abc123\n")))

    def test_conflitto_non_conta(self):
        self.assertFalse(pr_superate.contenuto_in_main("ai-house/a", "/c", git("abc123\n", "abc123\n", codice_unione=1)))

    def test_uscita_vuota(self):
        self.assertFalse(pr_superate.contenuto_in_main("ai-house/a", "/c", git("", "abc123")))


class SostituitaDaTest(unittest.TestCase):
    def test_trova_la_pr_piu_nuova_con_lo_stesso_testo(self):
        elenco = [{"number": 229, "body": "RILAVORA: rifai il pannello"},
                  {"number": 306, "body": "RILAVORA: rifai il pannello"},
                  {"number": 307, "body": "altro lavoro"}]
        self.assertEqual(pr_superate.sostituita_da(elenco[0], elenco), 306)

    def test_la_piu_nuova_non_e_sostituita(self):
        elenco = [{"number": 229, "body": "stesso"}, {"number": 306, "body": "stesso"}]
        self.assertIsNone(pr_superate.sostituita_da(elenco[1], elenco))

    def test_testo_vuoto_o_diverso(self):
        elenco = [{"number": 1, "body": ""}, {"number": 2, "body": ""}, {"number": 3, "body": "x"}]
        self.assertIsNone(pr_superate.sostituita_da(elenco[0], elenco))
        self.assertIsNone(pr_superate.sostituita_da(elenco[2], elenco))

    def test_conta_solo_i_primi_80_caratteri(self):
        a = {"number": 1, "body": "x" * 80 + "AAA"}
        b = {"number": 2, "body": "x" * 80 + "BBB"}
        self.assertEqual(pr_superate.sostituita_da(a, [a, b]), 2)


if __name__ == "__main__":
    unittest.main()
