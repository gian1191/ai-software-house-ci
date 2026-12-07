# prova-di-regola
"""Regola bloccante: il giro delle PR superate chiude le bozze superate, e solo quelle."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import pr_bozze_superate as b, pr_superate_giro

RAMO = "ai-house/Casa-1"
PR = {"number": 5, "headRefName": RAMO, "isDraft": True, "body": "x"}


def finto(base="sviluppo", suoi=("tools/a.py", "docs/guida/ai-software-house-20260101-000000-novita.md"),
          uniti=("tools/a.py", "tests/t.py"), altro_titolo="rosso al commit 2135a751", chiamate=None):
    def esegui(comando, **opzioni):
        if chiamate is not None:
            chiamate.append(comando)
        uscita, codice = "", 0
        if comando[:3] == ["gh", "pr", "view"]:
            dati = {"title": altro_titolo}
            if comando[3] == "5":
                dati = {"title": "rosso al commit e5187baf", "baseRefName": base, "createdAt": "2026-01-01T00:00:00Z",
                        "files": [{"path": p} for p in suoi]}
            uscita = json.dumps(dati)
        elif comando[:2] == ["git", "log"]:
            uscita = "\x01Unione PR 9 (ai-house/Casa-2)\n\n" + "\n".join(uniti) + "\n"
        elif comando[:2] in (["git", "merge-tree"], ["git", "rev-parse"], ["git", "diff"]):
            codice = 1
        return SimpleNamespace(returncode=codice, stdout=uscita)
    return esegui


class BozzeSuperateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = tmp.name
        sessione = Path(tmp.name) / "runs" / "Casa-1"
        sessione.mkdir(parents=True)
        os.utime(sessione, (time.time() - 3600,) * 2)
        self.sessione = sessione

    def motivo(self, pr=PR, **k):
        return b.bozza_superata(pr, self.cartella, finto(**k))

    def test_il_giro_applica_la_regola_e_cancella_il_ramo(self):
        chiamate = []
        pr_superate_giro.giro([PR], self.cartella, chiudere=True, esegui=finto(chiamate=chiamate))
        self.assertIn(["git", "push", "origin", "--delete", f"refs/heads/{RAMO}"], chiamate)
        self.assertEqual(pr_superate_giro.elenca([PR], self.cartella, finto()),
                         [(5, RAMO, "superata dall'unione della PR 9")])

    def test_in_dubbio_si_lascia(self):
        self.assertEqual(self.motivo(uniti=("tools/altro.py",)), "")  # file diversi
        self.assertEqual(self.motivo(altro_titolo="altro lavoro"), "")  # altro tema
        self.assertEqual(self.motivo(base="main"), "")
        self.assertEqual(self.motivo(suoi=()), "")
        self.assertEqual(self.motivo(dict(PR, isDraft=False)), "")
        self.assertEqual(self.motivo(dict(PR, headRefName="sviluppo")), "")
        self.assertEqual(b.bozza_superata(PR, self.cartella, lambda c, **k: SimpleNamespace(returncode=1, stdout="")), "")

    def test_nessuna_unione_successiva(self):
        base = finto()

        def esegui(comando, **k):
            return SimpleNamespace(returncode=0, stdout="") if comando[:2] == ["git", "log"] else base(comando, **k)
        self.assertEqual(b.bozza_superata(PR, self.cartella, esegui), "")

    def test_sessione_in_corso_o_senza_cartella(self):
        (self.sessione / "events.jsonl").write_text("x", encoding="utf-8")
        self.assertEqual(self.motivo(), "")
        self.assertEqual(self.motivo(dict(PR, headRefName="ai-house/Manca")), "")

    def test_escluse_non_si_toccano_mai(self):
        escluse = [dict(PR, number=726), dict(PR, headRefName="ai-house/Ai-Software-House-20261205-005904")]
        self.assertEqual(pr_superate_giro.elenca(escluse, self.cartella, finto()), [])
        self.assertEqual([self.motivo(p) for p in escluse], ["", ""])


if __name__ == "__main__":
    unittest.main()
