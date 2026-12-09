import sys
import unittest

from tools import unione_pr


class TestUnionePrSonar(unittest.TestCase):
    def test_controllo_sonar_prima_e_dopo(self):
        passi = unione_pr.passi_pr(211, "claude/x", "/r", "Revisione")
        nomi = [p["nome"] for p in passi]
        # S12: davanti a tutti c'è il «sì» del verde della copia pubblica
        self.assertEqual(nomi[:3], ["verde della copia pubblica", "crea cartella di lavoro", "Sonar prima"])
        self.assertLess(nomi.index("pubblica"), nomi.index("Sonar dopo"))
        self.assertLess(nomi.index("Sonar dopo"), nomi.index("chiudi la richiesta"))
        for nome in ("Sonar prima", "Sonar dopo"):
            comando = passi[nomi.index(nome)]["comando"]
            self.assertEqual(comando[0], sys.executable)
            self.assertEqual(comando[-3:], ["-m", "tools.sonar_conteggio", "controlla"])


if __name__ == "__main__":
    unittest.main()
