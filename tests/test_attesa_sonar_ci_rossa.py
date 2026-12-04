import unittest
from types import SimpleNamespace as R
from unittest import mock

from tools import qa_tools as qa


def repo_con(*controlli):
    commit = mock.MagicMock()
    commit.get_check_runs.return_value = list(controlli)
    commit.get_combined_status.return_value.statuses = []
    repo = mock.MagicMock()
    repo.get_commit.return_value = commit
    return repo


def ci(conclusione, stato="completed"):
    return R(name="Test e controlli", status=stato, conclusion=conclusione)


class AttesaSonarCiRossaTest(unittest.TestCase):
    def attendi(self, repo, timeout=600):
        orologio = [0.0]

        def dormi(secondi):
            orologio[0] += secondi

        with mock.patch.object(qa.time, "monotonic", lambda: orologio[0]), \
                mock.patch.object(qa.time, "sleep", dormi):
            return qa._wait_sonar_check(repo, "abcdef123", timeout, 20), orologio[0]

    def test_ci_rossa_dice_il_motivo_vero_senza_aspettare_tutto(self):
        esito, durata = self.attendi(repo_con(ci("failure")))
        self.assertFalse(esito["ok"])
        self.assertIn("Test su GitHub falliti sul commit abcdef1", esito["error"])
        self.assertEqual(durata, qa.ATTESA_DOPO_CI_ROSSA)

    def test_con_ci_rossa_vale_comunque_l_esito_sonar(self):
        sonar = R(name="SonarCloud Code Analysis", status="completed", conclusion="failure")
        esito, _ = self.attendi(repo_con(ci("failure"), sonar))
        self.assertTrue(esito["ok"])
        self.assertEqual(esito["conclusion"], "failure")

    def test_ci_in_corso_o_verde_aspetta_fino_alla_scadenza(self):
        for controllo in (ci(None, "in_progress"), ci("success")):
            esito, durata = self.attendi(repo_con(controllo))
            self.assertIn("non ha analizzato", esito["error"])
            self.assertEqual(durata, 600)


if __name__ == "__main__":
    unittest.main()
