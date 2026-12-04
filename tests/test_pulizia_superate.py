import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import pulizia_superate


class PassoTest(unittest.TestCase):
    def test_gh_non_risponde(self):
        esegui = lambda comando, **opzioni: SimpleNamespace(returncode=1, stdout="")
        self.assertEqual(pulizia_superate.passo(Path("/c"), esegui),
                         ["non riesco a leggere le PR: non chiudo niente"])

    def test_risposta_non_valida(self):
        esegui = lambda comando, **opzioni: SimpleNamespace(returncode=0, stdout="non json")
        self.assertEqual(pulizia_superate.passo(Path("/c"), esegui),
                         ["risposta di gh non valida: non chiudo niente"])

    def test_chiude_la_sostituita(self):
        elenco = [{"number": 20, "headRefName": "ai-house/vecchia", "body": "stesso testo"},
                  {"number": 30, "headRefName": "ai-house/nuova", "body": "stesso testo"}]
        chiamati = []

        def esegui(comando, **opzioni):
            chiamati.append(comando)
            if comando[:3] == ["gh", "pr", "list"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps(elenco))
            if comando[1] == "merge-tree":
                return SimpleNamespace(returncode=0, stdout="bbb\n")
            if comando[1] == "rev-parse":
                return SimpleNamespace(returncode=0, stdout="aaa\n")
            return SimpleNamespace(returncode=0, stdout="")

        righe = pulizia_superate.passo(Path("/c"), esegui)
        self.assertEqual(righe, ["PR 20 chiusa e ramo ai-house/vecchia cancellato"])
        self.assertIn(["gh", "pr", "close", "20"], chiamati)
        self.assertNotIn(["gh", "pr", "close", "30"], chiamati)


if __name__ == "__main__":
    unittest.main()
