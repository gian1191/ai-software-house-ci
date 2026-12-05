import unittest
from unittest import mock
from types import SimpleNamespace

from tools import pr_superate_giro

_SPENTO = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})  # non dipende da runs/ del Mac


def setUpModule():
    _SPENTO.start()


def tearDownModule():
    _SPENTO.stop()


ELENCO = [
    {"number": 10, "headRefName": "ai-house/gia-in-main", "body": "uno"},
    {"number": 20, "headRefName": "ai-house/vecchia", "body": "stesso testo"},
    {"number": 30, "headRefName": "ai-house/nuova", "body": "stesso testo"},
    {"number": 40, "headRefName": "feature/altrui", "body": "x"},
]


def finto(chiamati):
    def esegui(comando, **opzioni):
        chiamati.append(comando)
        if comando[1] == "merge-tree":
            albero = "aaa" if comando[-1] == "origin/ai-house/gia-in-main" else "bbb"
            return SimpleNamespace(returncode=0, stdout=albero + "\n")
        if comando[1] == "rev-parse":
            return SimpleNamespace(returncode=0, stdout="aaa\n")
        return SimpleNamespace(returncode=0, stdout="")
    return esegui


class GiroTest(unittest.TestCase):
    def test_elenca_senza_chiudere(self):
        chiamati = []
        righe = pr_superate_giro.giro(ELENCO, "/c", esegui=finto(chiamati))
        self.assertEqual(righe, ["PR 10 (ai-house/gia-in-main) si può chiudere: il suo lavoro è già in main",
                                 "PR 20 (ai-house/vecchia) si può chiudere: sostituita dalla PR 30"])
        self.assertFalse([c for c in chiamati if c[0] == "gh"])

    def test_chiude_solo_se_richiesto(self):
        chiamati = []
        righe = pr_superate_giro.giro(ELENCO, "/c", chiudere=True, esegui=finto(chiamati))
        self.assertEqual(len(righe), 2)
        chiusi = [c[3] for c in chiamati if c[:3] == ["gh", "pr", "close"]]
        self.assertEqual(chiusi, ["10", "20"])

    def test_nessuna_superata(self):
        self.assertEqual(pr_superate_giro.giro([], "/c", esegui=finto([])), ["nessuna PR superata"])


if __name__ == "__main__":
    unittest.main()
