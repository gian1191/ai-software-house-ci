import unittest

from tools import unione_pr


class PassoGateTest(unittest.TestCase):
    def passi(self):
        return unione_pr.passi_pr(352, "claude/x", "/r", "Revisione")

    def test_il_passo_gate_c_e_chiama_il_gate_della_pr(self):
        passo = next(p for p in self.passi() if p["nome"] == "Gate Sonar della PR")
        self.assertEqual(passo["comando"][1:], ["-m", "tools.sonar_gate_condizioni", "pr", "352"])
        self.assertEqual(passo["cartella"], "/r")

    def test_il_gate_viene_prima_di_portare_il_lavoro(self):
        nomi = [p["nome"] for p in self.passi()]
        self.assertLess(nomi.index("Gate Sonar della PR"), nomi.index("porta il lavoro"))
        self.assertLess(nomi.index("issue Sonar della PR"), nomi.index("Gate Sonar della PR"))


if __name__ == "__main__":
    unittest.main()
