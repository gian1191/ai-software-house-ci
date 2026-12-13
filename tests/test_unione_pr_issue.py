import sys
import unittest

from tools import unione_pr


class TestUnionePrIssue(unittest.TestCase):
    def test_passo_issue_sonar_dopo_sonar_prima(self):
        passi = unione_pr.passi_pr(7, "ai-house/x", "/r", "Revisione")
        nomi = [p["nome"] for p in passi]
        # S12: davanti a tutti c'è il «sì» del verde della copia pubblica
        self.assertEqual(nomi[:4], ["verde della copia pubblica", "crea cartella di lavoro", "Sonar prima",
                                    "issue Sonar della PR"])
        comando = passi[3]["comando"]
        self.assertEqual(comando, [sys.executable, "-m", "tools.sonar_pr", "7"])
        self.assertLess(nomi.index("issue Sonar della PR"), nomi.index("porta il lavoro"))


if __name__ == "__main__":
    unittest.main()
