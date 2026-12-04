import json
import subprocess
import unittest

from tools import pr_da_seguire


def finto(dati):
    def esegui(cmd, **_):
        esegui.cmd = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(dati), stderr="")
    return esegui


class TestVerso(unittest.TestCase):
    def setUp(self):
        pr_da_seguire._cache = None

    def test_dice_verso_quale_ramo_va_la_pr(self):
        esegui = finto([
            {"number": 1, "title": "a", "isDraft": False, "mergeable": "MERGEABLE", "createdAt": "2026-11-26T00:00:00Z",
             "headRefName": "ai-house/x", "baseRefName": "sviluppo"},
            {"number": 2, "title": "b", "isDraft": False, "mergeable": "MERGEABLE", "createdAt": "2026-11-26T00:00:00Z",
             "headRefName": "ai/y"},
        ])
        out = pr_da_seguire.elenco(esegui=esegui)
        self.assertIn("baseRefName", esegui.cmd[-1])
        self.assertEqual([p["verso"] for p in out], ["sviluppo", "main"])
