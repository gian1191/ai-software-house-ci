import unittest
from types import SimpleNamespace as R

from tools import promozione_elenco as e


def finto(main_log, sviluppo_log, rc=0):
    def esegui(args, **k):
        if rc:
            return R(returncode=rc, stdout="")
        return R(returncode=0, stdout=main_log if args[1] == "origin/main" else sviluppo_log)
    return esegui


class Testi(unittest.TestCase):
    def test_riassunto_con_numeri_e_commit_diretto(self):
        self.assertEqual(e.riassunto(["A (#623)", "B (#622)", "fix diretto"]), "PR 623, 622; fix diretto")

    def test_doppioni_tolti(self):
        self.assertEqual(e.sigle(["A (#1)", "B (#1)"]), ["#1"])

    def test_riassunto_lungo_e_vuoto(self):
        lungo = e.riassunto(["x" * 200])
        self.assertTrue(lungo.endswith("…"))
        self.assertLessEqual(len(lungo), e.MAX_TITOLO)
        self.assertEqual(e.riassunto([]), "")

    def test_messaggio_commit(self):
        m = e.messaggio_commit("ab12cd34", ["A (#623)"])
        self.assertTrue(m.startswith("Promozione da sviluppo ab12cd34: PR 623"))
        self.assertIn("- A (#623)", m)
        self.assertEqual(e.messaggio_commit("ab12cd34", []), "Promozione da sviluppo ab12cd34")

    def test_titolo_e_corpo_pr(self):
        self.assertIn("(controllo Sonar)", e.titolo_pr([]))
        self.assertIn("PR 623", e.titolo_pr(["A (#623)"]))
        self.assertEqual(e.corpo_pr([], "base"), "base")
        self.assertIn("- A (#623)", e.corpo_pr(["A (#623)"], "base"))


class Modifiche(unittest.TestCase):
    def test_salta_promozioni_e_unioni(self):
        esegui = finto("Promozione da sviluppo f94f691d\nvecchio\n",
                       "X (#623)\nUnisce main in sviluppo\nPromozione da sviluppo a16f2f74\n")
        self.assertEqual(e.modifiche(esegui=esegui), ["X (#623)"])

    def test_git_che_fallisce(self):
        self.assertEqual(e.modifiche(esegui=finto("", "", rc=1)), [])

    def test_nessuna_promozione_in_main(self):
        self.assertEqual(e.modifiche(esegui=finto("altro\n", "X (#1)\n")), [])


if __name__ == "__main__":
    unittest.main()
