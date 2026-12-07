import json
import os
import unittest
from unittest import mock

from tools import controlli_pubblici as cp
from tools import git_cruscotto_gh as cruscotto

PRIVATE = [{"number": 1, "headRefName": "ai-house/x", "statusCheckRollup": [{"name": "CI", "conclusion": "FAILURE"}]},
           {"number": 2, "headRefName": "altro", "statusCheckRollup": [{"name": "CI", "conclusion": "FAILURE"}]},
           {"number": 3, "headRefName": "ai/x", "statusCheckRollup": [{"name": "CI", "conclusion": "FAILURE"}]},
           {"number": 4, "headRefName": "ai/a/b", "statusCheckRollup": [{"name": "CI", "conclusion": "FAILURE"}]}]
COPIA = [{"headRefName": "casa/x", "statusCheckRollup": [{"name": "CI", "conclusion": "SUCCESS"}]},
         {"headRefName": "casa/claude-x", "statusCheckRollup": [{"name": "CI", "conclusion": "SUCCESS"}]}]


class TestCruscotto(unittest.TestCase):
    def setUp(self):
        self.chiesti = []

    def esegui(self, comando, **_altro):
        repo = comando[comando.index("--repo") + 1]
        self.chiesti.append(repo)
        dati = COPIA if repo == cp.REPO_COPIA else PRIVATE
        return mock.Mock(returncode=0, stdout=json.dumps(dati))

    def con(self, scelta):
        return mock.patch.dict(os.environ, {cp.VARIABILE: scelta})

    def test_accesa_mostra_i_controlli_della_copia(self):
        with self.con("1"):
            elenco = cruscotto.pr_aperte(self.esegui, repo=cp.REPO_PRIVATO)
            cruscotto.esecuzioni_ci(self.esegui, repo=cp.REPO_PRIVATO)
        # ai/x (sessione di Claude, S07) prende il verde di casa/claude-x; «altro» e «ai/a/b» restano come sono
        self.assertEqual([p["ci"] for p in elenco], ["verde", "rosso", "verde", "rosso"])
        self.assertEqual(self.chiesti, [cp.REPO_PRIVATO, cp.REPO_COPIA, cp.REPO_COPIA])

    def test_spenta_o_altro_repo_restano_come_prima(self):
        with self.con("0"):
            self.assertEqual(cruscotto.pr_aperte(self.esegui, repo=cp.REPO_PRIVATO)[0]["ci"], "rosso")
        with self.con("1"):
            self.assertEqual(cruscotto.pr_aperte(self.esegui, repo="a/b")[0]["ci"], "rosso")
        self.assertNotIn(cp.REPO_COPIA, self.chiesti)


if __name__ == "__main__":
    unittest.main()
