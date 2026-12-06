import unittest
from unittest import mock

from tools import segnalazioni_nuove as sn
from tools import sonar_copertura

VECCHIA = ("python:S1", "vecchia")
NUOVA = ("python:S2", "nuova")


def risposte(per_pr, con_sviluppo=True):
    def chiedi(token, percorso, **parametri):
        if percorso == "project_pull_requests/list":
            sviluppo = {"key": "1", "branch": "sviluppo", "base": "main"}
            return {"pullRequests": [sviluppo] if con_sviluppo else []}
        if percorso == "hotspots/search":
            return {"hotspots": []}
        return {"issues": [{"rule": r, "component": "p:uno", "message": m, "line": 7}
                           for r, m in per_pr[parametri["pullRequest"]]]}
    return mock.patch.object(sonar_copertura, "_chiedi", chiedi)


class SegnalazioniNuoveTest(unittest.TestCase):
    def test_solo_quelle_che_sviluppo_non_ha(self):
        with risposte({"1": [VECCHIA], "9": [VECCHIA, NUOVA]}):
            self.assertEqual([v.regola for v in sn.nuove("t", 9)], ["python:S2"])
            self.assertIn("python:S2 in uno riga 7", sn.motivo("t", 9))

    def test_lavoro_pulito(self):
        with risposte({"1": [VECCHIA], "9": [VECCHIA]}):
            self.assertIsNone(sn.motivo("t", 9))

    def test_la_pr_di_sviluppo_conta_tutto(self):
        with risposte({"1": [VECCHIA]}):
            self.assertEqual(len(sn.nuove("t", 1)), 1)

    def test_senza_pr_di_sviluppo_conta_tutto(self):
        with risposte({"9": [VECCHIA]}, con_sviluppo=False):
            self.assertEqual(len(sn.nuove("t", 9)), 1)

    def test_risposta_incomprensibile(self):
        with mock.patch.object(sonar_copertura, "_chiedi", return_value={}):
            self.assertRaises(sonar_copertura.CoperturaNonLetta, sn.elenco, "t", 9)


if __name__ == "__main__":
    unittest.main()
