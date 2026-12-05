import unittest
from unittest import mock

from tools import sonar_pr


def _risposta(totale):
    r = mock.Mock()
    r.json.return_value = {"paging": {"total": totale}}
    r.raise_for_status.return_value = None
    return r


class TestSonarPr(unittest.TestCase):
    def setUp(self):
        # il progetto privato: l'interruttore vero del Mac non deve cambiare l'esito
        spento = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})
        spento.start()
        self.addCleanup(spento.stop)

    def test_issue_aperte_pr_restituisce_il_totale(self):
        with mock.patch("tools.sonar_pr.requests.get", return_value=_risposta(3)) as get:
            self.assertEqual(sonar_pr.issue_aperte_pr(7, "tok"), 3)
        parametri = get.call_args.kwargs["params"]
        self.assertEqual(parametri["pullRequest"], "7")
        self.assertEqual(parametri["resolved"], "false")

    def test_main_ferma_se_ci_sono_issue(self):
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": "tok"}), \
                mock.patch("tools.sonar_pr.requests.get", return_value=_risposta(3)):
            self.assertEqual(sonar_pr.main(["7"]), 1)

    def test_main_passa_senza_issue(self):
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": "tok"}), \
                mock.patch("tools.sonar_pr.requests.get", return_value=_risposta(0)):
            self.assertEqual(sonar_pr.main(["7"]), 0)

    def test_main_ferma_senza_token(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(sonar_pr.main(["7"]), 1)


if __name__ == "__main__":
    unittest.main()
