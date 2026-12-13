import json
import unittest
from types import SimpleNamespace
from unittest import mock

from tools import ci_verde, controlli_pubblici as cp, pr_bozze_ferme, verde_ufficiale as v

PR = {"headRefName": "ai-house/x", "isDraft": True, "updatedAt": "2020-01-01T00:00:00Z",
      "statusCheckRollup": [{"conclusion": "FAILURE"}]}


def interruttore(valore):
    return mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": valore})


def risposta(testo, codice=0):
    return lambda comando, **opzioni: SimpleNamespace(returncode=codice, stdout=testo)


class VerdeUfficialeTest(unittest.TestCase):
    def test_acceso_risponde_solo_la_copia(self):
        def mai(*a, **k):
            raise AssertionError("CI privata letta")
        for stato, atteso in ((cp.VERDE, ci_verde.VERDE), (cp.ROSSO, ci_verde.ROSSO),
                              (cp.ATTESA, ci_verde.IN_CORSO), (cp.FERMO, ci_verde.SCONOSCIUTO)):
            with interruttore("1"):
                self.assertEqual(v.verde("sviluppo", mai, lambda base, s=stato: cp.Esito(s, ""), mai), atteso)

    def test_spento_legge_la_privata(self):
        with interruttore("0"):
            self.assertEqual(v.verde("main", risposta("abc\n"), stato=lambda c: ci_verde.VERDE), ci_verde.VERDE)
            self.assertEqual(v.verde("main", risposta("", 1)), ci_verde.SCONOSCIUTO)
            self.assertEqual(v.esiti_pr(PR), ["FAILURE"])

    def test_giri_illeggibili(self):
        self.assertEqual(v.giri_ci("sviluppo", risposta("no")), [])
        self.assertEqual(v.giri_ci("sviluppo", risposta("{}")), [])
        self.assertEqual(v.giri_ci("sviluppo", risposta("x", 1)), [])

    def test_k10_copia_accesa_solo_i_giri_del_commit_della_copia(self):
        sha = "a" * 40
        giri = [{"databaseId": 1, "headSha": "b" * 40, "status": "completed", "conclusion": "failure",
                 "testa": cp.REPO_COPIA},
                {"databaseId": 2, "headSha": sha, "status": "completed", "conclusion": "failure",
                 "testa": "estraneo/ai-software-house-ci"},
                {"databaseId": 3, "headSha": sha, "status": "completed", "conclusion": "failure",
                 "testa": "GIAN1191/ai-software-house-ci"},
                "non un giro"]
        chiamate = []

        def esegui(comando):
            chiamate.append(comando)
            if comando[:2] == ["git", "ls-remote"]:
                return SimpleNamespace(returncode=0, stdout=f"{sha}\trefs/heads/sviluppo\n")
            return SimpleNamespace(returncode=0, stdout=json.dumps(giri))
        with interruttore("1"):
            self.assertEqual([g["databaseId"] for g in v.giri_ci("sviluppo", esegui)], [3])
        self.assertEqual(chiamate[0], ["git", "ls-remote", v.URL_COPIA, "refs/heads/sviluppo"])

    def test_k10_copia_accesa_sha_illeggibile_nessun_giro(self):
        def esegui(comando):
            if comando[:2] == ["git", "ls-remote"]:
                return SimpleNamespace(returncode=0, stdout="non uno sha\n")
            raise AssertionError("senza sha non si leggono i giri")
        with interruttore("1"):
            self.assertEqual(v.giri_ci("sviluppo", esegui), [])
            self.assertEqual(v.giri_ci("sviluppo", lambda c: SimpleNamespace(returncode=2, stdout="")), [])
            with self.assertRaises(ValueError):
                v.giri_ci("--upload-pack=x", esegui)

    def test_bozza_giudicata_dalla_copia(self):
        verde = json.dumps([{"statusCheckRollup": [{"conclusion": "SUCCESS"}]}])
        with interruttore("1"):
            self.assertEqual(pr_bozze_ferme.bozza_ferma(PR, esegui=risposta(verde)), "")
            self.assertEqual(pr_bozze_ferme.bozza_ferma(PR, esegui=risposta("[]")), "")  # la copia non sa: si lascia
            self.assertIsNone(v.esiti_pr({"headRefName": "altro"}, risposta(verde)))
            rosso = verde.replace("SUCCESS", "FAILURE")
            self.assertIn("Sonar rosso", pr_bozze_ferme.bozza_ferma(PR, esegui=risposta(rosso)))


if __name__ == "__main__":
    unittest.main()
