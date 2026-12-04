"""Prove di tools/git_cruscotto_gh.py e delle rotte /git e /api/git dell'ufficio."""
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import git_cruscotto_gh as g
from tools import visual_office


def finto(codice=0, uscita="[]", errore=None):
    chiamate = []

    def esegui(comando, **opzioni):
        chiamate.append(comando)
        if errore:
            raise errore
        return SimpleNamespace(returncode=codice, stdout=uscita)
    esegui.chiamate = chiamate
    return esegui


def per_comando(risposte):
    """Finto `gh`/`git`: risponde in base alle prime parole del comando."""
    def esegui(comando, **opzioni):
        chiave = " ".join(comando[:2])
        return SimpleNamespace(returncode=0, stdout=risposte.get(chiave, "[]"))
    return esegui


class EsitoControlliTest(unittest.TestCase):
    def test_vuoto(self):
        for vuoto in (None, []):
            self.assertEqual(g.esito_controlli(vuoto), {"ci": "nessuno", "sonar": "nessuno"})

    def test_rosso_in_corso_verde(self):
        self.assertEqual(g.esito_controlli([{"name": "CI", "conclusion": "FAILURE"}])["ci"], "rosso")
        self.assertEqual(g.esito_controlli([{"name": "CI", "state": "ERROR"}])["ci"], "rosso")
        misto = [{"name": "CI", "status": "IN_PROGRESS"}, {"name": "b", "conclusion": "SUCCESS"}]
        self.assertEqual(g.esito_controlli(misto)["ci"], "in corso")
        self.assertEqual(g.esito_controlli([{"name": "CI", "conclusion": "SUCCESS"}, "x", None])["ci"], "verde")

    def test_sonar_separato(self):
        r = g.esito_controlli([{"name": "SonarCloud Code Analysis", "conclusion": "FAILURE"}])
        self.assertEqual(r, {"ci": "nessuno", "sonar": "rosso"})

    def test_saltato_e_neutro_non_sono_verdi(self):
        for esito in ("SKIPPED", "NEUTRAL"):
            self.assertEqual(g.esito_controlli([{"name": "CI", "conclusion": esito}])["ci"], "nessuno")
        saltato_e_ok = [{"name": "a", "conclusion": "SKIPPED"}, {"name": "b", "conclusion": "SUCCESS"}]
        self.assertEqual(g.esito_controlli(saltato_e_ok)["ci"], "verde")

    def test_stato_vuoto_non_e_verde(self):
        self.assertEqual(g.esito_controlli([{"name": "CI"}])["ci"], "in corso")
        self.assertEqual(g.esito_controlli([{"name": "CI", "conclusion": ""}])["ci"], "in corso")


class RepoTest(unittest.TestCase):
    def test_da_variabile(self):
        with mock.patch.dict("os.environ", {"GIT_CRUSCOTTO_REPO": "a/b"}):
            self.assertEqual(g.repo_corrente(finto()), "a/b")

    def test_da_origin(self):
        for url in ("https://github.com/gian1191/ai-software-house.git", "git@github.com:gian1191/ai-software-house"):
            with mock.patch.dict("os.environ", {"GIT_CRUSCOTTO_REPO": ""}):
                self.assertEqual(g.repo_corrente(finto(uscita=url + "\n")), "gian1191/ai-software-house")

    def test_non_trovato(self):
        with mock.patch.dict("os.environ", {"GIT_CRUSCOTTO_REPO": ""}):
            self.assertIsNone(g.repo_corrente(finto(codice=1)))
            self.assertIsNone(g.repo_corrente(finto(uscita="https://altro.it/x/y")))
            self.assertIsNone(g.repo_corrente(finto(errore=OSError())))
            self.assertIsNone(g.repo_corrente(finto(errore=subprocess.TimeoutExpired("git", 1))))


class ElenchiTest(unittest.TestCase):
    def test_pr_aperte(self):
        dati = [{"number": 1, "title": "t" * 200, "headRefName": "r", "baseRefName": "main", "url": "u",
                 "createdAt": "x", "isDraft": True, "statusCheckRollup": [{"name": "CI", "conclusion": "SUCCESS"}]}, "no"]
        esegui = finto(uscita=json.dumps(dati))
        out = g.pr_aperte(esegui, repo="a/b")
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["numero"], len(out[0]["titolo"]), out[0]["bozza"], out[0]["ci"]), (1, 120, True, "verde"))
        self.assertIn("a/b", esegui.chiamate[0])

    def test_pr_chiuse(self):
        dati = [{"number": 2, "title": "a", "mergedAt": "m", "closedAt": "c"}, {"number": 3, "closedAt": "c"}]
        out = g.pr_chiuse(finto(uscita=json.dumps(dati)), repo="a/b")
        self.assertEqual([(p["unita"], p["quando"]) for p in out], [(True, "m"), (False, "c")])

    def test_esecuzioni(self):
        out = g.esecuzioni_ci(finto(uscita=json.dumps([{"name": "CI", "conclusion": None, "status": "queued"}])), repo="a/b")
        self.assertEqual((out[0]["esito"], out[0]["stato"]), ("", "queued"))

    def test_gh_in_errore_da_lista_vuota(self):
        for esegui in (finto(codice=1), finto(uscita="{rotto"), finto(uscita='{"a": 1}'), finto(errore=OSError()),
                       finto(errore=subprocess.TimeoutExpired("gh", 1))):
            self.assertEqual(g.pr_aperte(esegui, repo="a/b"), [])

    def test_senza_repo_non_chiama_gh(self):
        with mock.patch.dict("os.environ", {"GIT_CRUSCOTTO_REPO": ""}):
            esegui = finto(codice=1)
            self.assertEqual(g.pr_chiuse(esegui), [])
            self.assertEqual([c for c in esegui.chiamate if c[0] == "gh"], [])


class CruscottoTest(unittest.TestCase):
    def setUp(self):
        g._cache.update(quando=0.0, dati=None)

    def test_cache_breve(self):
        esegui = per_comando({"git remote": "https://github.com/a/b.git"})
        with mock.patch.dict("os.environ", {"GIT_CRUSCOTTO_REPO": ""}):
            primo = g.cruscotto(esegui, ora=lambda: 100.0)
            self.assertEqual(primo["repo"], "a/b")
            self.assertIs(g.cruscotto(finto(codice=1), ora=lambda: 105.0), primo)
            self.assertIsNot(g.cruscotto(esegui, ora=lambda: 200.0), primo)


class RotteTest(unittest.TestCase):
    def test_pagina_e_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = visual_office.serve(port=0, runs_dir=Path(tmp), watch=False)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_address[1]}"
            try:
                with mock.patch.object(g, "cruscotto", return_value={"repo": "a/b", "aperte": []}):
                    with urllib.request.urlopen(base + "/api/git", timeout=5) as r:
                        self.assertEqual(json.loads(r.read())["repo"], "a/b")
                with urllib.request.urlopen(base + "/git", timeout=5) as r:
                    self.assertIn("cosa succede su git", r.read().decode())
                with urllib.request.urlopen(base + "/static/git.js", timeout=5) as r:
                    self.assertIn("/api/git", r.read().decode())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
