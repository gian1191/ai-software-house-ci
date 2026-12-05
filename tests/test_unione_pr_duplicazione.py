import unittest

from tools import unione_pr


class TestUnionePrDuplicazione(unittest.TestCase):
    def test_controllo_duplicazione_prima_e_dopo(self):
        passi = unione_pr.passi_pr(211, "claude/x", "/r", "Revisione")
        nomi = [p["nome"] for p in passi]
        self.assertLess(nomi.index("Duplicazione prima"), nomi.index("pubblica"))
        self.assertLess(nomi.index("pubblica"), nomi.index("Duplicazione dopo"))
        for nome in ("Duplicazione prima", "Duplicazione dopo"):
            comando = passi[nomi.index(nome)]["comando"]
            self.assertEqual(comando[-3:], ["-m", "tools.sonar_duplicazione", "controlla"])


if __name__ == "__main__":
    unittest.main()
