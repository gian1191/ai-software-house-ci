import unittest

from tools import unione_pr

SONAR = {"name": "SonarCloud Code Analysis", "status": "COMPLETED", "conclusion": "SUCCESS"}


def pr(numero=5, ramo="claude/x", controlli=None, **resto):
    base = {"number": numero, "headRefName": ramo, "isDraft": False, "mergeable": "MERGEABLE",
            "statusCheckRollup": [SONAR] if controlli is None else controlli}
    base.update(resto)
    return base


class TestUnionePr(unittest.TestCase):
    def test_pronta_con_sonar_verde_su_ramo_claude(self):
        self.assertTrue(unione_pr.pronta(pr()))

    def test_non_pronta_senza_sonar_o_con_controllo_rosso_o_in_corso(self):
        self.assertFalse(unione_pr.pronta(pr(controlli=[])))
        self.assertFalse(unione_pr.pronta(pr(controlli=[{"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}])))
        self.assertFalse(unione_pr.pronta(pr(controlli=[dict(SONAR, conclusion="FAILURE")])))
        self.assertFalse(unione_pr.pronta(pr(controlli=[dict(SONAR, status="IN_PROGRESS", conclusion=None)])))

    def test_non_pronta_se_bozza_in_conflitto_o_ramo_main(self):
        self.assertFalse(unione_pr.pronta(pr(isDraft=True)))
        self.assertFalse(unione_pr.pronta(pr(mergeable="CONFLICTING")))
        self.assertFalse(unione_pr.pronta(pr(ramo="main")))

    def test_prossima_prende_la_piu_vecchia_pronta(self):
        elenco = [pr(9), pr(4, isDraft=True), pr(7), pr(3, mergeable="CONFLICTING")]
        self.assertEqual(unione_pr.prossima(elenco)["number"], 7)
        self.assertIsNone(unione_pr.prossima([pr(4, isDraft=True)]))

    def test_ricetta_funziona_con_qualunque_nome_di_ramo(self):
        passi = unione_pr.passi_pr(211, "claude/project-thread-ixehky", "/r", "Revisione")
        self.assertEqual(passi[0]["comando"], ["tools/session_sync.sh", "start", "pr-211"])
        self.assertIn(["git", "merge", "--squash", "origin/claude/project-thread-ixehky"], [p["comando"] for p in passi])
        self.assertEqual(passi[-1]["comando"], ["git", "push", "origin", "--delete", "claude/project-thread-ixehky"])
        nomi = [p["nome"] for p in passi]
        self.assertLess(nomi.index("revisione firmata"), nomi.index("pubblica"))
        self.assertLess(nomi.index("pubblica"), nomi.index("chiudi la richiesta"))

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
