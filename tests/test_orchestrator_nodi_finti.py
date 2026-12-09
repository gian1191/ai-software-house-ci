"""Prove dei nodi di orchestrator che parlano con GitHub, Sonar, simulatore e git: tutto finto."""
import io
import json
import logging
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import orchestrator as orch


def nodi(**extra):
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = {"project": {"name": "P", "path": "/p"}, "mobile": {"max_steps": 2}, "github": {}, "sonar": {}, "workflow": {}}
    n.context, n.roles, n.publish, n.mobile_on = {}, {}, True, False
    n.prompts = {orch.QA: "QA"}
    for chiave, valore in extra.items():
        setattr(n, chiave, valore)
    return n


def stato(**extra):
    base = {**orch.initial_state("compito", "sess"), "worktree": "/tmp/wt", "base_sha": "base", "head_sha": "head",
            "published_sha": "base", "cycle": 1}
    base.update(extra)
    return base


class PubblicazioneTest(unittest.TestCase):
    def corri(self, risposte, st=None):
        """Esegue publish_and_wait; restituisce (update, chiamate, ctx, errore)."""
        n = nodi()
        chiamate = []

        def finto(ctx, azione, **k):
            chiamate.append(azione)
            return risposte[azione]
        update = {"test_report": {"passed": True}}
        ctx = errore = None
        with mock.patch.object(orch, "github_automation_tool", side_effect=finto), \
                mock.patch.object(orch.workspace, "changed_files", return_value=[]), \
                mock.patch.object(orch.visual_office, "emit"), redirect_stdout(io.StringIO()):
            try:
                ctx = n.publish_and_wait(st or stato(), update)
            except orch.InfraError as err:
                errore = str(err)
        return update, chiamate, ctx, errore

    def test_percorso_completo(self):
        risposte = {"create_branch": {"ok": True}, "push_files": {"ok": True, "commit": "c1"},
                    "open_pull_request": {"ok": True, "number": 7, "url": "http://pr"}, "wait_sonar_check": {"ok": True}}
        update, chiamate, ctx, _ = self.corri(risposte)
        self.assertEqual(chiamate, ["create_branch", "push_files", "open_pull_request", "wait_sonar_check"])
        self.assertEqual((update["pr_number"], update["published_sha"], ctx.pr_number), (7, "head", 7))

    def test_senza_commit_nuovo_non_aspetta_sonar(self):
        risposte = {"push_files": {"ok": True}, "open_pull_request": {"ok": True, "number": 7, "url": "u"}}
        _, chiamate, _, _ = self.corri(risposte, stato(published_sha="gia"))
        self.assertEqual(chiamate, ["push_files", "open_pull_request"])

    def test_errori_diventano_infra_error(self):
        casi = [({"create_branch": {"ok": False, "error": "no"}}, "Branch GitHub non creato"),
                ({"create_branch": {"ok": True}, "push_files": {"ok": False, "skipped": "s"}}, "Commit non pubblicato"),
                ({"create_branch": {"ok": True}, "push_files": {"ok": True},
                  "open_pull_request": {"ok": False, "error": "e"}}, "Draft PR non aperta"),
                ({"create_branch": {"ok": True}, "push_files": {"ok": True, "commit": "c"},
                  "open_pull_request": {"ok": True, "number": 1, "url": "u"},
                  "wait_sonar_check": {"ok": False, "error": "scaduto"}}, "scaduto")]
        for risposte, testo in casi:
            with self.subTest(testo):
                self.assertRegex(self.corri(risposte)[3], testo)

    def test_release_spento_e_acceso(self):
        spento = nodi(publish=False).release(stato())
        self.assertIn("spento", spento["conversation"][0]["content"])
        n = nodi()
        with mock.patch.object(n, "publish_and_wait", side_effect=lambda s, u: u.update(pr_url="http://pr")):
            update = n.release(stato(test_report={"passed": True}))
        self.assertIn("http://pr", update["conversation"][0]["content"])

    def test_sonar(self):
        n = nodi()
        with mock.patch.object(orch, "test_code_quality_sonar", return_value={"infra_error": "giù"}):
            with self.assertRaises(orch.InfraError):
                n.sonar(stato())
        with mock.patch.object(orch, "test_code_quality_sonar", return_value={"passed": False, "quality_gate": "ERROR",
                                                                               "failed_conditions": [], "issues": []}):
            fallito = n.sonar(stato())
        self.assertTrue(fallito["checks_failed"])
        self.assertIn("Sonar non passa", fallito["conversation"][0]["content"])
        with mock.patch.object(orch, "test_code_quality_sonar", return_value={"passed": True, "quality_gate": "OK",
                                                                               "failed_conditions": [], "issues": []}):
            ok = n.sonar(stato())
        self.assertFalse(ok["checks_failed"])

    def test_publisher(self):
        n = nodi(mobile_on=True)
        with mock.patch.object(orch, "github_automation_tool", return_value={"ok": True, "url": "http://pr"}) as gh:
            update = n.publisher(stato(qa_notes="nota", visual_report="vis", dev_task="fatto"))
        self.assertEqual(update["pr_url"], "http://pr")
        self.assertIn("nota", gh.call_args.kwargs["summary"])
        self.assertTrue(gh.call_args.kwargs["ready"])
        with mock.patch.object(orch, "github_automation_tool", return_value={"ok": False, "error": "e"}):
            update = n.publisher(stato(pr_url="vecchio"))
        self.assertEqual(update["pr_url"], "vecchio")
        self.assertIn("PR non aggiornata", update["conversation"][0]["content"])


class MobileTest(unittest.TestCase):
    def test_bersaglio_con_pagina_servita(self):
        n = nodi()
        n.config["mobile"] = {"serve_path": "/index.html"}
        with mock.patch.object(orch.workspace, "serve_directory", return_value=("srv", 8123)):
            ctx, server = n.mobile_target(stato())
        self.assertEqual(server, "srv")
        self.assertEqual(ctx.mobile["web_url"], "http://127.0.0.1:8123/index.html")
        self.assertIsNone(ctx.mobile["app_path"])

    def test_bersaglio_con_build_o_niente(self):
        n = nodi()
        n.config["mobile"] = {"build_app_path": "build/App.app"}
        ctx, server = n.mobile_target(stato())
        self.assertEqual(ctx.mobile["app_path"], "/tmp/wt/build/App.app")
        self.assertIsNone(server)
        n.config["mobile"] = {}
        self.assertEqual(n.mobile_target(stato())[1], None)

    def ispeziona(self, risposte, passi=2, approvato_ok=True):
        n = nodi()
        n.config["mobile"] = {"max_steps": passi}
        server = mock.MagicMock()
        with mock.patch.object(n, "mobile_target", return_value=(mock.MagicMock(), server)), \
                mock.patch.object(orch, "call_free_model_with_tools", side_effect=list(risposte)), \
                mock.patch.object(orch, "call_free_model", return_value='{"approved": false, "feedback": "boh"}') as finale, \
                mock.patch.object(orch, "execute_tool", return_value={"elements": ["Button 'Ok'"], "analysis": "vedo Ok"}), \
                mock.patch.object(orch, "close_mobile_session") as chiudi, \
                mock.patch.object(orch.visual_office, "emit"), redirect_stdout(io.StringIO()):
            esito = n.mobile_inspection(stato(), "istruzione", "prompt")
        return esito, server, chiudi, finale

    def test_verdetto_diretto_chiude_sempre(self):
        verdetto = '{"approved": false, "feedback": "rotto"}'
        esito, server, chiudi, _ = self.ispeziona([{"role": "assistant", "content": verdetto}])
        self.assertEqual(esito, verdetto)
        chiudi.assert_called_once()
        server.shutdown.assert_called_once()

    def test_usa_gli_strumenti_poi_approva_con_prove(self):
        chiamata = {"role": "assistant", "content": "", "tool_calls": [
            {"id": "1", "function": {"name": "interactive_mobile_test", "arguments": "{}"}}]}
        verdetto = json.dumps({"approved": True, "feedback": "ok", "evidence": ["Ok"]})
        esito, _, _, _ = self.ispeziona([chiamata, {"role": "assistant", "content": verdetto}])
        self.assertEqual(esito, verdetto)

    def test_passi_finiti_senza_prove(self):
        senza_prove = json.dumps({"approved": True, "feedback": "ok"})
        esito, _, chiudi, finale = self.ispeziona([{"role": "assistant", "content": senza_prove}] * 2)
        self.assertFalse(json.loads(esito)["approved"])
        chiudi.assert_called_once()


class SessioniTest(unittest.TestCase):
    def test_setup_logging(self):
        radice = logging.getLogger()
        vecchi = radice.handlers[:]
        radice.handlers = []
        try:
            orch.setup_logging()
            self.assertEqual(logging.getLogger("httpx").level, logging.WARNING)
        finally:
            radice.handlers = vecchi

    def test_pulizia_sessioni(self):
        with tempfile.TemporaryDirectory() as d:
            casa = Path(d)
            for nome, finita in (("a", True), ("b", False), ("c", True)):
                (casa / "runs" / nome / "worktree").mkdir(parents=True)
                if finita:
                    (casa / "runs" / nome / "finished").write_text("")
            (casa / "runs" / "senza-worktree").mkdir()
            with mock.patch.object(orch, "HOUSE_DIR", casa), \
                    mock.patch.object(orch.workspace, "git", side_effect=lambda *a, **k: "/proj/.git" if "--git-common-dir" in a else "ramo"), \
                    mock.patch.object(orch.workspace, "file_non_salvati", return_value=[]), \
                    mock.patch.object(orch.workspace, "remove_worktree", return_value="") as togli, redirect_stdout(io.StringIO()) as out:
                tolte = orch.clean_sessions()
                a_secco = orch.clean_sessions(dry_run=True)
        self.assertEqual(tolte, ["a", "c"])
        self.assertEqual(a_secco, ["a", "c"])
        self.assertEqual(togli.call_count, 2)
        self.assertIn("non conclusa", out.getvalue())

    def test_main_lancia_la_sessione(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(orch.sys, "argv", ["o", "--project-path", d, "--task", "fai", "--thread-id", "T"]), \
                mock.patch.object(orch, "load_config", return_value={"project": {"name": "P"}, "workflow": {}}), \
                mock.patch.object(orch, "run") as run:
            orch.main()
        run.assert_called_once_with({"project": {"name": "P"}, "workflow": {}}, "fai", "T")

    def test_main_senza_cartella(self):
        with mock.patch.object(orch.sys, "argv", ["o", "--project-path", "/non/esiste"]):
            with self.assertRaises(SystemExit):
                orch.main()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(orch.sys, "argv", ["o", "--project-path", d]), \
                mock.patch.object(orch, "load_config", return_value={"project": {"name": "P"}, "workflow": {"task": "dal config"}}), \
                mock.patch.object(orch, "run") as run:
            orch.main()
        self.assertEqual(run.call_args.args[1], "dal config")


if __name__ == "__main__":
    unittest.main()
