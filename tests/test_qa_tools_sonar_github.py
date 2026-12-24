"""Prove di qa_tools: Sonar e GitHub con risposte e repository finti."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import requests

from tools import qa_tools as qa


def risposta(stato=200, dati=None):
    r = mock.MagicMock()
    r.status_code = stato
    r.json.return_value = dati
    if stato >= 400 and stato != 404:
        r.raise_for_status.side_effect = requests.HTTPError(str(stato))
    return r


GATE_OK = {"projectStatus": {"status": "OK", "conditions": []}}
GATE_KO = {"projectStatus": {"status": "ERROR", "conditions": [
    {"status": "ERROR", "metricKey": "new_coverage", "actualValue": "70", "errorThreshold": "80", "comparator": "LT"},
    {"status": "OK", "metricKey": "x"}]}}
ISSUES = {"facets": [{"property": "types", "values": [{"val": "BUG", "count": 2}, {"val": "VULNERABILITY", "count": 1}]}],
          "paging": {"total": 3},
          "issues": [{"type": "BUG", "severity": "MAJOR", "rule": "r", "message": "m", "component": "p:a.py", "line": 4}]}


class SnapshotTest(unittest.TestCase):
    def test_pr_senza_analisi(self):
        with mock.patch.object(qa.requests, "get", return_value=risposta(404)):
            self.assertIsNone(qa._sonar_snapshot("http://s", "t", None, "p", {"pullRequest": "1"}))

    def test_report_con_condizioni_e_conteggi(self):
        with mock.patch.object(qa.requests, "get", side_effect=[risposta(200, GATE_KO), risposta(200, ISSUES)]) as get:
            rep = qa._sonar_snapshot("http://s", "t", "org", "p", {"branch": "main"})
        self.assertEqual(rep["quality_gate"], "ERROR")
        self.assertEqual((rep["bugs"], rep["vulnerabilities"], rep["issues_total"]), (2, 1, 3))
        self.assertEqual(rep["failed_conditions"][0]["metric"], "new_coverage")
        self.assertEqual(rep["issues"][0]["file"], "a.py")
        params = get.call_args_list[1].kwargs["params"]
        self.assertEqual(params["inNewCodePeriod"], "true")
        self.assertEqual(params["organization"], "org")

    def test_pr_non_chiede_il_periodo_nuovo(self):
        with mock.patch.object(qa.requests, "get", side_effect=[risposta(200, GATE_OK), risposta(200, {})]) as get:
            rep = qa._sonar_snapshot("http://s", "t", None, "p", {"pullRequest": "3"})
        self.assertNotIn("inNewCodePeriod", get.call_args_list[1].kwargs["params"])
        self.assertEqual(rep["issues_total"], 0)

    def test_errore_http_si_propaga(self):
        with mock.patch.object(qa.requests, "get", return_value=risposta(500)):
            with self.assertRaises(requests.HTTPError):
                qa._sonar_snapshot("http://s", "t", None, "p", {})


class QualitaSonarTest(unittest.TestCase):
    def ctx(self, **sonar):
        return qa.ToolContext(project_path=Path("/p"), sonar={"project_key": "p", **sonar})

    def test_non_configurato(self):
        self.assertIn("skipped", qa.test_code_quality_sonar(qa.ToolContext(project_path=Path("/p"))))
        self.assertIn("skipped", qa.test_code_quality_sonar(self.ctx(enabled=False)))

    def test_senza_token(self):
        with mock.patch.dict(qa.os.environ, {}, clear=False):
            qa.os.environ.pop("SONAR_TOKEN", None)
            self.assertIn("skipped", qa.test_code_quality_sonar(self.ctx()))
            self.assertIn("infra_error", qa.test_code_quality_sonar(self.ctx(), pull_request=3))

    def corri(self, ctx, report, **argomenti):
        with mock.patch.dict(qa.os.environ, {"SONAR_TOKEN": "t"}), \
                mock.patch.object(qa, "_sonar_snapshot", return_value=report), \
                mock.patch.object(qa, "local_git_branch", return_value="main"):
            return qa.test_code_quality_sonar(ctx, **argomenti)

    def test_pr_passa_o_non_passa(self):
        buono = {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 0, "issues_total": 0}
        out = self.corri(self.ctx(), buono, pull_request=5)
        self.assertTrue(out["passed"])
        self.assertIn("pullRequest=5", out["dashboard"])
        self.assertFalse(self.corri(self.ctx(), {**buono, "bugs": 1}, pull_request=5)["passed"])
        self.assertFalse(self.corri(self.ctx(), {**buono, "quality_gate": "ERROR"}, pull_request=5)["passed"])

    def test_pr_della_sessione_dal_contesto(self):
        ctx = self.ctx()
        ctx.pr_number = 9
        buono = {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 0, "issues_total": 0}
        self.assertEqual(self.corri(ctx, buono)["pull_request"], 9)

    def test_pr_senza_analisi(self):
        self.assertIn("infra_error", self.corri(self.ctx(), None, pull_request=5))

    def test_senza_pr_e_solo_informativo(self):
        out = self.corri(self.ctx(), {"quality_gate": "OK"})
        self.assertTrue(out["passed"] and out["informational"])
        self.assertEqual(out["branch"], "main")
        self.assertEqual(self.corri(self.ctx(), None)["quality_gate"], "n/d")

    def test_rete_giu(self):
        with mock.patch.dict(qa.os.environ, {"SONAR_TOKEN": "t"}), \
                mock.patch.object(qa, "_sonar_snapshot", side_effect=requests.ConnectionError("giù")):
            self.assertIn("non raggiungibile", qa.test_code_quality_sonar(self.ctx(), pull_request=1)["infra_error"])


class TokenERepoTest(unittest.TestCase):
    def test_token_da_ambiente_o_gh(self):
        with mock.patch.dict(qa.os.environ, {"GITHUB_TOKEN": "env"}):
            self.assertEqual(qa.github_token(), "env")
        with mock.patch.dict(qa.os.environ, {}, clear=False):
            qa.os.environ.pop("GITHUB_TOKEN", None)
            with mock.patch.object(qa.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "gh-tok\n", "")):
                self.assertEqual(qa.github_token(), "gh-tok")
            with mock.patch.object(qa.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
                self.assertIsNone(qa.github_token())

    def test_repo_senza_token(self):
        with mock.patch.object(qa, "github_token", return_value=None):
            with self.assertRaises(RuntimeError):
                qa._github_repo(qa.ToolContext(project_path=Path("/p")))

    def test_repo_dal_nome_o_dal_remoto(self):
        with mock.patch.object(qa, "github_token", return_value="t"), mock.patch("github.Github") as gh:
            gh.return_value.get_repo.side_effect = lambda nome: R(full_name=nome)
            qa._github_repo(qa.ToolContext(project_path=Path("/p"), github={"repo": "me/x"}))
            gh.return_value.get_repo.assert_called_with("me/x")
            url = subprocess.CompletedProcess([], 0, "git@github.com:me/y.git\n", "")
            with mock.patch.object(qa.subprocess, "run", return_value=url):
                qa._github_repo(qa.ToolContext(project_path=Path("/p")))
            gh.return_value.get_repo.assert_called_with("me/y")
            with mock.patch.object(qa.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "boh", "")):
                with self.assertRaises(RuntimeError):
                    qa._github_repo(qa.ToolContext(project_path=Path("/p")))


class RamiEFileTest(unittest.TestCase):
    def test_crea_ramo_nuovo_ed_esistente(self):
        from github import GithubException
        repo = mock.MagicMock(default_branch="main")
        repo.get_branch.return_value.commit.sha = "abc"
        ctx = qa.ToolContext(project_path=Path("/p"))
        with mock.patch.object(qa.ramo_base, "scelto", return_value=None):
            out = qa._create_branch(repo, ctx, "nuovo", None)
            self.assertEqual((out["created"], out["branch"], out["base"]), (True, "nuovo", "main"))
            repo.create_git_ref.assert_called_with("refs/heads/nuovo", "abc")
            repo.create_git_ref.side_effect = GithubException(422, {}, {})
            self.assertFalse(qa._create_branch(repo, ctx, None, "sha1")["created"])
            repo.create_git_ref.side_effect = GithubException(500, {}, {})
            with self.assertRaises(GithubException):
                qa._create_branch(repo, ctx, "x", "sha1")

    def test_push_senza_file(self):
        self.assertIn("skipped", qa._push_files(mock.MagicMock(), "b", [], "m"))

    def test_push_testo_binario_e_cancellato(self):
        repo = mock.MagicMock()
        repo.create_git_blob.return_value.sha = "blob"
        repo.get_git_commit.return_value.tree = "albero"
        repo.create_git_commit.return_value.sha = "nuovo"
        files = [{"path": "a.txt", "content": b"ciao", "mode": "100644"},
                 {"path": "b.bin", "content": b"\xff\xfe", "mode": "100755"},
                 {"path": "c.txt", "content": None, "mode": "100644"}]
        out = qa._push_files(repo, "ramo", files, "msg")
        self.assertEqual(out["commit"], "nuovo")
        self.assertEqual(out["files"], ["a.txt", "b.bin", "c.txt"])
        self.assertEqual(repo.create_git_blob.call_args_list[1].args[1], "base64")
        repo.get_git_ref.return_value.edit.assert_called_with("nuovo")


class AttesaSonarTest(unittest.TestCase):
    def test_trova_check_completato(self):
        commit = mock.MagicMock()
        commit.get_check_runs.return_value = [R(name="Altro", status="completed", conclusion="success"),
                                              R(name="SonarCloud Code Analysis", status="completed", conclusion="success")]
        repo = mock.MagicMock()
        repo.get_commit.return_value = commit
        out = qa._wait_sonar_check(repo, "abcdef123", 10, 1)
        self.assertEqual(out["conclusion"], "success")

    def test_trova_stato_classico(self):
        commit = mock.MagicMock()
        commit.get_check_runs.return_value = []
        commit.get_combined_status.return_value.statuses = [R(context="SonarCloud Code Analysis", state="failure")]
        repo = mock.MagicMock()
        repo.get_commit.return_value = commit
        self.assertEqual(qa._wait_sonar_check(repo, "abc", 10, 1)["conclusion"], "failure")

    def test_scade_il_tempo(self):
        commit = mock.MagicMock()
        commit.get_check_runs.return_value = []
        commit.get_combined_status.return_value.statuses = []
        repo = mock.MagicMock()
        repo.get_commit.return_value = commit
        with mock.patch.object(qa.time, "sleep") as sleep:
            out = qa._wait_sonar_check(repo, "abcdef123", 0, 1)
        self.assertFalse(out["ok"])
        self.assertIn("abcdef1", out["error"])


class CorpoPrTest(unittest.TestCase):
    def test_corpo_completo(self):
        testo = qa._pr_body("riassunto", {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 0, "note": "n", "dashboard": "http://d"},
                            {"command": "pytest", "passed": True, "output": "ok"}, "visto")
        for atteso in ("riassunto", "`pytest`: **superati**", "Quality Gate: **OK**", "Nota: n", "[Cruscotto](http://d)", "visto"):
            self.assertIn(atteso, testo)

    def test_corpo_vuoto_e_test_falliti(self):
        testo = qa._pr_body("", None, None, None)
        self.assertIn("Nessun comando di test configurato.", testo)
        self.assertIn("Report non disponibile.", testo)
        self.assertIn("Test visivi non eseguiti.", testo)
        self.assertIn("falliti", qa._pr_body("x", {"skipped": 1}, {"passed": False, "command": "c"}, None))

    def test_corpo_con_ordine(self):
        self.assertTrue(qa._pr_body_with_order("s", None, None, None, None, "r").startswith("Ordine: non indicato · ramo: r"))


COSA_OK = "Il controllo delle PR ora blocca quelle senza le sezioni e con il testo troppo corto."


class AzioneGithubTest(unittest.TestCase):
    def corri(self, azione, ctx=None, repo=None, **argomenti):
        ctx = ctx or qa.ToolContext(project_path=Path("/p"), apply_patches=True, branch="b")
        repo = repo or mock.MagicMock(default_branch="main")
        with mock.patch.object(qa, "_github_repo", return_value=repo), \
                mock.patch.object(qa.ramo_base, "scelto", return_value=None):
            return qa.github_automation_tool(ctx, azione, **argomenti)

    def test_errore_generico_e_azione_sconosciuta(self):
        with mock.patch.object(qa, "_github_repo", side_effect=RuntimeError("no")):
            self.assertIn("RuntimeError: no", qa.github_automation_tool(qa.ToolContext(project_path=Path("/p")), "x")["error"])
        self.assertIn("Azione sconosciuta", self.corri("boh")["error"])

    def test_senza_ramo(self):
        ctx = qa.ToolContext(project_path=Path("/p"))
        self.assertIn("Nessun branch", self.corri("push_files", ctx)["error"])

    def test_create_branch_e_push(self):
        with mock.patch.object(qa, "_create_branch", return_value={"ok": True}) as crea:
            self.assertTrue(self.corri("create_branch")["ok"])
        crea.assert_called_once()
        ctx = qa.ToolContext(project_path=Path("/p"), apply_patches=False, branch="b")
        self.assertIn("skipped", self.corri("push_files", ctx))
        with mock.patch.object(qa, "_push_files", return_value={"ok": True}) as push:
            self.assertTrue(self.corri("push_files", files=[{"path": "a"}])["ok"])
        self.assertEqual(push.call_args.args[3], "Modifiche del Developer_Agent")

    def test_wait_sonar(self):
        self.assertIn("richiede lo sha", self.corri("wait_sonar_check")["error"])
        with mock.patch.object(qa, "_wait_sonar_check", return_value={"ok": True}) as attesa:
            self.corri("wait_sonar_check", sha="abc")
        self.assertEqual(attesa.call_args.args[1:4], ("abc", 600, 20))

    def test_apre_pr_nuova_e_la_segna_pronta(self):
        repo = mock.MagicMock(default_branch="main")
        repo.owner.login = "me"
        repo.get_pulls.return_value.totalCount = 0
        pr = repo.create_pull.return_value
        pr.draft, pr.html_url, pr.number = True, "http://pr", 12
        with mock.patch("tools.pr_rifiuto.motivo_rifiuto", return_value=None):
            out = self.corri("open_pull_request", repo=repo, title="Titolo", summary=COSA_OK, ready=True,
                             test_report={"output": "log", "passed": True, "command": "c"})
        self.assertEqual(out, {"ok": True, "url": "http://pr", "number": 12})
        pr.mark_ready_for_review.assert_called_once()
        self.assertTrue(repo.create_pull.call_args.kwargs["draft"])

    def test_aggiorna_pr_esistente(self):
        repo = mock.MagicMock(default_branch="main")
        repo.owner.login = "me"
        repo.get_pulls.return_value.totalCount = 1
        esistente = repo.get_pulls.return_value.__getitem__.return_value
        esistente.draft, esistente.number = False, 3
        with mock.patch("tools.pr_rifiuto.motivo_rifiuto", return_value=None):
            out = self.corri("open_pull_request", repo=repo, title="T", summary=COSA_OK)
        self.assertEqual(out["number"], 3)
        esistente.edit.assert_called_once()
        repo.create_pull.assert_not_called()

    def test_corpo_con_sezioni_fisse(self):
        corpo = qa._pr_body_sezioni(COSA_OK, {"quality_gate": "OK", "dashboard": "http://d"},
                                    {"command": "c", "passed": False, "output": "log"}, None, "ord", "ramo")
        for atteso in ("## Cosa cambia", "## Perché", "## Test", "**falliti**", "[cruscotto](http://d)", "ord", "log"):
            self.assertIn(atteso, corpo)
        vuoto = qa._pr_body_sezioni("", None, None, None, None, "r")
        self.assertIn("non indicato", vuoto)
        self.assertIn("Nessun comando di test", vuoto)

    def test_cosa_cambia_difettosa_viene_riscritta_una_volta(self):
        for riassunto in ("troppo corta", "This change makes the checks stricter for every pull request."):
            repo = mock.MagicMock(default_branch="main")
            repo.get_pulls.return_value.totalCount = 0
            out = self.corri("open_pull_request", repo=repo, title="Titolo", summary=riassunto)
            self.assertTrue(out["ok"])
            corpo = repo.create_pull.call_args.kwargs["body"]
            self.assertIn("Modifiche fatte dalla casa", corpo)
            self.assertNotIn(riassunto, corpo)

    def test_se_rifiuta_ancora_non_si_pubblica(self):
        repo = mock.MagicMock(default_branch="main")
        with mock.patch("tools.testo_pr.controlla_pr", return_value=["«Cosa cambia» più corta di 40 caratteri"]) as controlla:
            out = self.corri("open_pull_request", repo=repo, title="Titolo", summary="troppo corta")
        self.assertFalse(out["ok"])
        self.assertIn("difetti", out["error"])
        self.assertEqual(controlla.call_count, 2)
        repo.create_pull.assert_not_called()

    def test_pr_rifiutata(self):
        with mock.patch("tools.pr_rifiuto.motivo_rifiuto", return_value="troppo vaga"):
            self.assertIn("PR non pubblicata: troppo vaga", self.corri("open_pull_request")["error"])


class UgualeAllaBaseTest(unittest.TestCase):
    def repo(self, stato):
        from github import GithubException
        repo = mock.MagicMock()
        repo.get_contents.side_effect = GithubException(stato, {}, {})
        return repo

    def test_file_che_nella_base_non_c_e_e_uguale_solo_se_cancellato(self):
        self.assertTrue(qa._uguale_alla_base(self.repo(404), "sha", {"path": "a.py", "content": None}))
        self.assertFalse(qa._uguale_alla_base(self.repo(404), "sha", {"path": "a.py", "content": b"x"}))

    def test_altri_errori_di_github_non_si_nascondono(self):
        from github import GithubException
        with self.assertRaises(GithubException) as errore:
            qa._uguale_alla_base(self.repo(500), "sha", {"path": "a.py", "content": None})
        self.assertEqual(errore.exception.status, 500)


if __name__ == "__main__":
    unittest.main()
