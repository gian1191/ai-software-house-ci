import unittest

from tools import unione_pr

class TestUnionePr(unittest.TestCase):
    def test_ricetta_funziona_con_qualunque_nome_di_ramo(self):
        passi = unione_pr.passi_pr(211, "claude/project-thread-ixehky", "/r", "Revisione")
        self.assertEqual(passi[0]["nome"], "verde della copia pubblica")  # S12: prima di tutto il «sì»
        self.assertEqual(passi[1]["comando"], ["tools/session_sync.sh", "start", "pr-211"])
        self.assertIn(["git", "merge", "--squash", "origin/claude/project-thread-ixehky"], [p["comando"] for p in passi])
        self.assertEqual(passi[-1]["comando"], ["git", "push", "origin", "--delete", "refs/heads/claude/project-thread-ixehky"])
        nomi = [p["nome"] for p in passi]
        self.assertLess(nomi.index("revisione firmata"), nomi.index("pubblica"))
        self.assertLess(nomi.index("pubblica"), nomi.index("chiudi la richiesta"))

    def test_main_master_e_ramo_base_mai_uniti(self):
        for ramo in ("main", "master", "sviluppo"):
            with self.assertRaises(ValueError):
                unione_pr.passi_pr(1, ramo, "/r", "Revisione")

    def test_ricetta_non_legge_i_controlli_del_privato(self):
        comandi = str([p["comando"] for p in unione_pr.passi_pr(1, "claude/x", "/r", "Revisione")])
        self.assertNotIn("statusCheckRollup", comandi)
        self.assertNotIn("checks", comandi.replace("land_checks", ""))

    def test_tema_della_richiesta(self):
        self.assertEqual(unione_pr.tema_pr("12"), "pr-12")

    def test_stop_se_sonar_peggiora(self):
        ok = {"gate": "OK", "nuove": 0}
        self.assertIsNone(unione_pr.sonar_peggiorato(ok, ok))
        self.assertIn("Quality Gate", unione_pr.sonar_peggiorato(ok, {"gate": "ERROR", "nuove": 0}))
        self.assertIn("issue nuove", unione_pr.sonar_peggiorato(ok, {"gate": "OK", "nuove": 2}))
        rosso = {"gate": "ERROR", "nuove": 14}
        self.assertIsNone(unione_pr.sonar_peggiorato(rosso, rosso))

    def test_ramo_non_valido_solleva_errore(self):
        with self.assertRaises(ValueError) as ctx:
            unione_pr.passi_pr(1, "main; rm -rf /", "/tmp", "test")
        self.assertEqual(str(ctx.exception), "nome ramo non valido")
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(1, "main && malicious", "/tmp", "test")
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(1, "main|evil", "/tmp", "test")
        # Rami validi non sollevano errore
        unione_pr.passi_pr(1, "claude/feature", "/tmp", "test")
        unione_pr.passi_pr(1, "ai-house/123", "/tmp", "test")
        unione_pr.passi_pr(1, "feature_branch-1", "/tmp", "test")


if __name__ == "__main__":
    unittest.main()
