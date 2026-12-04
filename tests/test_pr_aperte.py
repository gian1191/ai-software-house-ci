import json
import subprocess
import unittest
from types import SimpleNamespace

from tools import pr_aperte


def finto(codice=0, uscita="[]", errore=None):
    def esegui(comando, **opzioni):
        if errore:
            raise errore
        return SimpleNamespace(returncode=codice, stdout=uscita)
    return esegui


class PrAperteTest(unittest.TestCase):
    def test_conta_tutte_tranne_la_promozione(self):
        elenco = json.dumps([{"headRefName": "ai-house/a", "baseRefName": "sviluppo"},
                             {"headRefName": "claude/x", "baseRefName": "main"},
                             {"headRefName": "sviluppo", "baseRefName": "main"}])
        self.assertEqual(pr_aperte.conta_ai_house(finto(uscita=elenco)), 2)

    def test_elenco_vuoto(self):
        self.assertEqual(pr_aperte.conta_ai_house(finto(uscita="[]")), 0)

    def test_gh_fallisce(self):
        self.assertIsNone(pr_aperte.conta_ai_house(finto(codice=1)))
        self.assertIsNone(pr_aperte.conta_ai_house(finto(errore=OSError("gh non c'è"))))
        self.assertIsNone(pr_aperte.conta_ai_house(finto(errore=subprocess.TimeoutExpired("gh", 60))))

    def test_risposta_non_json(self):
        self.assertIsNone(pr_aperte.conta_ai_house(finto(uscita="non json")))


if __name__ == "__main__":
    unittest.main()
