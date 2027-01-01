"""Test unitari della Ai-Software-House: niente rete, niente modelli, niente Docker.

Esecuzione:  .venv/bin/python -m unittest discover -s tests -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))
# Nei test la cascata fa un solo giro: niente attese tra un giro e l'altro.
os.environ["GATEWAY_RETRY_DELAYS"] = ""
os.environ["GATEWAY_PROVIDER_STATUS"] = "0"  # niente chiamate a FreeLLMAPI nei test

import model_gateway  # noqa: E402
import orchestrator as orch  # noqa: E402
import start_house  # noqa: E402
from tools import project_config, qa_tools, workspace  # noqa: E402


class SfondatoArgvTest(unittest.TestCase):
    """Verifica che --sfondo non venga passato al processo figlio."""

    @mock.patch("start_house.subprocess.Popen")
    @mock.patch("start_house.sys.stdout.reconfigure")
    @mock.patch("start_house.time.strftime", return_value="20260101-120000")
    def test_argv_excludes_sfondo(self, mock_strftime, mock_reconfigure, mock_popen):
        """La lista argv costruita per Popen non deve contenere '--sfondo'."""
        # Simula argomenti da riga di comando con --sfondo
        test_argv = [
            "start_house.py",
            "--project-path", "/tmp/progetto",
            "--task", "fai qualcosa",
            "--sfondo",
            "--free",
            "--ricerca",
        ]
        with mock.patch.object(sys, "argv", test_argv):
            start_house.main()

        # Verifica che Popen sia stato chiamato
        mock_popen.assert_called_once()
        # Estrae la lista argv passata a Popen (primo argomento posizionale)
        called_argv = mock_popen.call_args[0][0]
        # Il primo elemento è l'eseguibile, il resto sono gli argomenti
        self.assertNotIn("--sfondo", called_argv,
                         "argv passato a Popen non deve contenere '--sfondo'")
        # Verifica che gli altri argomenti siano presenti
        self.assertIn("--project-path", called_argv)
        self.assertIn("/tmp/progetto", called_argv)
        self.assertIn("--task", called_argv)
        self.assertIn("fai qualcosa", called_argv)
        self.assertIn("--free", called_argv)
        self.assertIn("--ricerca", called_argv)


class BackgroundArgvTest(unittest.TestCase):
    """Verifica che la lista argv per subprocess.Popen nel blocco --sfondo non contenga '--sfondo'."""

    def test_argv_excludes_sfondo_flag(self):
        # Simula il parsing degli argomenti come farebbe main() con --sfondo
        parser = start_house.argparse.ArgumentParser()
        parser.add_argument("--project-path", type=Path)
        parser.add_argument("--task")
        parser.add_argument("--thread-id")
        parser.add_argument("--clean", action="store_true")
        parser.add_argument("--claude")
        parser.add_argument("--claude-ruoli", default="*")
        parser.add_argument("--claude-login", action="store_true")
        parser.add_argument("--free", action="store_true")
        parser.add_argument("--ricerca", action="store_true")
        parser.add_argument("--sviluppo", action="store_true")
        parser.add_argument("--sfondo", action="store_true")
        args = parser.parse_args([
            "--project-path", "/tmp/proj",
            "--task", "fai qualcosa",
            "--sfondo",
            "--free",
            "--ricerca"
        ])

        new_argv = start_house.background_argv(args)
        if args.clean:
            new_argv.append("--clean")

        # Verifica che --sfondo NON sia nella lista
        self.assertNotIn("--sfondo", new_argv)
        # Verifica che gli altri flag ci siano
        self.assertIn("--project-path", new_argv)
        self.assertIn("/tmp/proj", new_argv)
        self.assertIn("--task", new_argv)
        self.assertIn("fai qualcosa", new_argv)
        self.assertIn("--free", new_argv)
        self.assertIn("--ricerca", new_argv)


class DeveloperPathsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        (self.root / "a.py").write_text("x = 1\n")

    def test_normalize_path(self):
        self.assertEqual(workspace.normalize_path("./a.py", self.root), "a.py")
        self.assertEqual(workspace.normalize_path(str(self.root / "sub" / "b.py"), self.root), "sub/b.py")
        with self.assertRaises(ValueError):
            workspace.normalize_path("/mnt/data/a.py", self.root)

    def test_apply_edits_accepts_absolute_path_inside_project(self):
        edit = workspace.Edit(str(self.root / "a.py"), "x = 1\n", "x = 2\n")
        workspace.apply_edits(self.root, [edit], [])
        self.assertEqual((self.root / "a.py").read_text(), "x = 2\n")

    def test_apply_edits_rejects_invented_absolute_path(self):
        edit = workspace.Edit("/workspace/a.py", "x = 1\n", "x = 2\n")
        with self.assertRaises(ValueError) as ctx:
            workspace.apply_edits(self.root, [edit], [])
        self.assertIn("fuori dal progetto", str(ctx.exception))
        self.assertEqual((self.root / "a.py").read_text(), "x = 1\n")

    def test_wrong_format_detection(self):
        for text in ("COMMAND: cat a.py", "<function_calls>", '<invoke name="read_file">', "<tool_call>"):
            self.assertTrue(workspace.wrong_format(text))
        self.assertFalse(workspace.wrong_format("FILE: a.py\n<<<<<<< SEARCH"))

    def test_guess_requests_only_existing_project_files(self):
        reply = "COMMAND: cat /mnt/data/a.py && cat a.py && cat missing.py"
        self.assertEqual(workspace.guess_requests(reply, self.root), [("read", "a.py", 1, 200)])

    def test_fulfil_requests_rejects_outside_path(self):
        out = workspace.fulfil_requests(self.root, [("read", "/mnt/data/a.py", 1, 10)])
        self.assertIn("fuori dal progetto", out)

    def test_project_header_has_real_path_and_example(self):
        header = workspace.project_header(self.root, [{"path": "a.py", "bytes": 6}], ["a.py"])
        self.assertIn(str(self.root), header)
        self.assertIn("FILE: a.py", header)
        self.assertIn("<<<<<<< SEARCH", header)
        self.assertIn(">>>>>>> REPLACE", header)

    def test_seed_house_lessons_saves_all(self):
        config = {"memory": {"enabled": True}, "project": {"name": "demo"}}
        with mock.patch.object(orch.memory, "save_lesson") as save:
            orch.seed_house_lessons(config)
        self.assertEqual(save.call_count, len(orch.HOUSE_LESSONS))


class FakeLessonsCollection:
    """Collezione Chroma finta: una lezione è 'vicina' solo se il testo è identico."""

    def __init__(self):
        self.docs, self.metas, self.updates = {}, {}, 0

    def query(self, query_texts, n_results, where=None, include=None):
        for lesson_id, doc in self.docs.items():
            if doc == query_texts[0]:
                return {"ids": [[lesson_id]], "distances": [[0.0]], "metadatas": [[self.metas[lesson_id]]]}
        return {"ids": [[]], "distances": [[]], "metadatas": [[]]}

    def add(self, ids, documents, metadatas):
        for i, d, m in zip(ids, documents, metadatas):
            self.docs[i], self.metas[i] = d, m

    def update(self, ids, metadatas):
        self.updates += 1
        for i, m in zip(ids, metadatas):
            self.metas[i] = m


class DatabaseUrlTest(unittest.TestCase):
    def test_database_url_returns_database_url_when_set(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:pass@host/db"}, clear=True):
            self.assertEqual(orch.database_url(), "postgresql://user:pass@host/db")

    def test_database_url_builds_from_postgres_password(self):
        with mock.patch.dict(os.environ, {"POSTGRES_PASSWORD": "secret"}, clear=True):
            self.assertEqual(orch.database_url(), "postgresql://langgraph:secret@localhost:5432/langgraph")

    def test_database_url_builds_with_custom_user_and_db(self):
        with mock.patch.dict(os.environ, {"POSTGRES_USER": "custom", "POSTGRES_PASSWORD": "pwd", "POSTGRES_DB": "mydb"}, clear=True):
            self.assertEqual(orch.database_url(), "postgresql://custom:pwd@localhost:5432/mydb")

    def test_database_url_raises_when_neither_set(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError) as cm:
                orch.database_url()
            self.assertEqual(str(cm.exception), "Imposta DATABASE_URL nel file .env")

    def test_database_url_raises_when_postgres_password_empty(self):
        with mock.patch.dict(os.environ, {"POSTGRES_PASSWORD": ""}, clear=True):
            with self.assertRaises(ValueError) as cm:
                orch.database_url()
            self.assertEqual(str(cm.exception), "Imposta DATABASE_URL nel file .env")


class SeedLessonsTest(unittest.TestCase):
    def seed(self, enabled: bool, fake: FakeLessonsCollection):
        config = {"memory": {"enabled": enabled, "url": "http://finto:8000"}, "project": {"name": "demo"}}
        with mock.patch.dict(orch.memory._collections, {orch.memory.LESSONS: fake}), \
                mock.patch.object(orch.memory, "_disabled", False):
            orch.seed_house_lessons(config)

    def test_disabled_memory_saves_nothing(self):
        fake = FakeLessonsCollection()
        self.seed(False, fake)
        self.assertEqual(fake.docs, {})

    def test_saves_missing_and_second_call_changes_nothing(self):
        fake = FakeLessonsCollection()
        self.seed(True, fake)
        self.assertEqual(len(fake.docs), len(orch.HOUSE_LESSONS))
        before = {k: dict(v) for k, v in fake.metas.items()}
        self.seed(True, fake)
        self.assertEqual(len(fake.docs), len(orch.HOUSE_LESSONS))  # nessun duplicato
        self.assertEqual(fake.updates, 0)
        self.assertEqual(fake.metas, before)  # confidenza invariata


class PathEscapeTest(unittest.TestCase):
    def test_relative_paths_escaping_project_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for bad in ("../x", "a/../../x", "./../x", ".."):
                with self.subTest(path=bad):
                    with self.assertRaises(ValueError) as ctx:
                        workspace.normalize_path(bad, root)
                    self.assertIn("fuori dal progetto", str(ctx.exception))
            self.assertEqual(workspace.normalize_path("a/b.py", root), "a/b.py")
            self.assertEqual(workspace.normalize_path("./a.py", root), "a.py")
            self.assertEqual(workspace.normalize_path("a/../b.py", root), "b.py")

    def test_empty_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for empty in ("", "   ", ".", "./", "a/..", str(root)):
                with self.subTest(path=empty):
                    with self.assertRaises(ValueError) as ctx:
                        workspace.normalize_path(empty, root)
                    self.assertIn("percorso vuoto", str(ctx.exception))

    def test_read_requests_with_none(self):
        self.assertEqual(workspace.read_requests(None), [])

    def test_parse_edits_with_none(self):
        self.assertEqual(workspace.parse_edits(None), [])

    def test_model_gateway_fallback_on_none(self):
        from model_gateway import _complete
        with mock.patch.dict(os.environ, {"GATEWAY_RETRY_DELAYS": ""}), \
             mock.patch.object(model_gateway.modelli_ammessi, "di_un_cliente", return_value=False), \
             mock.patch.object(model_gateway, "_client") as client:
            # Primo modello: risposta con content=None (simula risposta vuota/None)
            # La struttura deve avere choices[0].message.content per essere compatibile con _complete_once
            mock_choice1 = mock.Mock()
            mock_choice1.message = mock.Mock()
            mock_choice1.message.content = None
            mock_choice1.message.tool_calls = None
            
            mock_response1 = mock.Mock()
            mock_response1.choices = [mock_choice1]
            # usage deve avere attributi numerici per _record_usage
            mock_usage1 = mock.Mock()
            mock_usage1.prompt_tokens = 10
            mock_usage1.completion_tokens = 5
            mock_usage1.total_tokens = 15
            mock_response1.usage = mock_usage1
            
            mock_raw1 = mock.Mock()
            mock_raw1.headers = {}
            mock_raw1.parse.return_value = mock_response1
            
            # Secondo modello: risposta valida
            mock_choice2 = mock.Mock()
            mock_choice2.message = mock.Mock()
            mock_choice2.message.content = "ok"
            mock_choice2.message.tool_calls = None
            
            mock_response2 = mock.Mock()
            mock_response2.choices = [mock_choice2]
            mock_usage2 = mock.Mock()
            mock_usage2.prompt_tokens = 10
            mock_usage2.completion_tokens = 5
            mock_usage2.total_tokens = 15
            mock_response2.usage = mock_usage2
            
            mock_raw2 = mock.Mock()
            mock_raw2.headers = {}
            mock_raw2.parse.return_value = mock_response2
            
            client.chat.completions.with_raw_response.create.side_effect = [
                mock_raw1,
                mock_raw2
            ]
            
            result = _complete([], ["model1", "model2"])
            self.assertEqual(result.content, "ok")
            self.assertEqual(client.chat.completions.with_raw_response.create.call_count, 2)


class DeveloperRetryTest(unittest.TestCase):
    EDIT = "Ecco.\nFILE: a.txt\n<<<<<<< SEARCH\nuno\n=======\ndue\n>>>>>>> REPLACE\n"

    def run_developer(self, replies):
        replies = iter(replies)
        calls = []

        def fake(messages, project_context=None, **kwargs):
            calls.append(messages)
            return next(replies)

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "a.txt").write_text("uno\n")
            config = orch.load_config(project)
            config["memory"]["enabled"] = False
            nodes = orch.HouseNodes(config)
            state = {**orch.initial_state("t", "s"), "worktree": tmp, "dev_task": "Cambia uno in due",
                     "selection": {"files": ["a.txt"], "keywords": []}, "cycle": 1}
            with mock.patch.object(orch, "call_free_model", fake), \
                    mock.patch.object(workspace, "commit_all", return_value="abc123"), \
                    mock.patch.object(orch.log, "warning") as warn:
                update = nodes.developer(state)
            content = (project / "a.txt").read_text()
        return update, calls, warn, content

    def test_non_git_folder_logs_repo_map_failure_and_continues(self):
        update, calls, warn, _ = self.run_developer([self.EDIT])
        self.assertTrue(any("repo_map" in str(c.args[0]) for c in warn.call_args_list))
        self.assertEqual(update["edit_error"], "")

    def test_no_change_needed_does_not_retry(self):
        update, calls, _, content = self.run_developer(["Nessuna modifica necessaria: il codice è già corretto."])
        self.assertEqual(len(calls), 1)
        self.assertEqual(content, "uno\n")
        self.assertEqual(update["edit_error"], "")  # nessun ciclo inutile a valle
        self.assertNotIn("head_sha", update)

    def test_command_reply_mentioning_no_change_still_retries(self):
        update, calls, _, content = self.run_developer(
            ["COMMAND: cat a.txt\nNessuna modifica necessaria", self.EDIT])
        self.assertEqual(len(calls), 2)
        self.assertEqual(content, "due\n")
        self.assertEqual(update["edit_error"], "")

    def test_no_change_phrase_in_the_middle_of_a_sentence_still_retries(self):
        update, calls, _, content = self.run_developer(
            ["Non vedo nessuna modifica da fare, però ci penso.", self.EDIT])
        self.assertEqual(len(calls), 2)
        self.assertEqual(content, "due\n")

    def test_help_text_appears_once_after_several_attempts(self):
        update, calls, _, _ = self.run_developer(["COMMAND: cat a.txt", "COMMAND: ls", self.EDIT])
        self.assertEqual(len(calls), 3)
        for messages in calls:
            self.assertEqual(messages[-1]["content"].count("Percorso reale del progetto:"), 1)

    def test_good_blocks_applied_and_bad_one_asked_again_in_same_cycle(self):
        bad = "FILE: a.txt\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"
        full = "FILE: a.txt\n<<<<<<< SEARCH\n=======\ndue\n>>>>>>> REPLACE\n"
        update, calls, _, content = self.run_developer([self.EDIT + bad, full])
        self.assertEqual(content, "due\n")  # il blocco giusto non si perde
        self.assertEqual(len(calls), 2)
        # dopo UN SEARCH sbagliato si chiede subito il file intero (PR 468), anche se un blocco era giusto
        self.assertIn("Riscrivi PER INTERO", calls[1][-1]["content"])
        self.assertEqual(update["edit_error"], "")

    def test_bad_block_fixed_by_the_retry(self):
        bad = "FILE: a.txt\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"
        fixed = "FILE: a.txt\n<<<<<<< SEARCH\n=======\ntre\n>>>>>>> REPLACE\n"  # file intero, come chiede la casa
        update, calls, _, content = self.run_developer([self.EDIT + bad, fixed])
        self.assertEqual(content, "tre\n")
        self.assertNotIn("Blocchi non applicati", update["conversation"][0]["content"])

    def test_reply_cut_by_the_token_limit_keeps_complete_blocks_and_asks_the_rest(self):
        cut = self.EDIT + "FILE: a.txt\n<<<<<<< SEARCH\ndue\n=======\ntr"
        rest = "FILE: a.txt\n<<<<<<< SEARCH\ndue\n=======\ntre\n>>>>>>> REPLACE\n"
        update, calls, _, content = self.run_developer([cut, rest])
        self.assertEqual(content, "tre\n")  # il primo blocco tenuto, il secondo arrivato dopo
        self.assertIn("TAGLIATA", calls[1][-1]["content"])
        self.assertEqual(update["edit_error"], "")

    def test_command_reply_then_valid_reply_in_same_cycle(self):
        update, calls, _, content = self.run_developer(["COMMAND: cat a.txt", self.EDIT])
        self.assertEqual(len(calls), 2)
        self.assertIn("non era nel formato richiesto", calls[1][-1]["content"])
        self.assertEqual(update["edit_error"], "")
        self.assertEqual(update["head_sha"], "abc123")
        self.assertEqual(content, "due\n")
        self.assertNotIn("cycle", update)  # il ciclo non è stato consumato
        self.assertIn("FILE: a.txt", update["conversation"][0]["content"])


class TrimMessagesTest(unittest.TestCase):
    def test_keeps_first_request_and_last_instruction_whole(self):
        big = "x" * 10000
        messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "richiesta " + big}]
        messages += [{"role": "assistant", "content": f"a{i} " + big} for i in range(10)]
        messages.append({"role": "user", "content": "istruzione " + big})
        out = model_gateway.trim_messages(messages, max_history=4, max_chars=100)
        self.assertEqual(out[0]["role"], "system")
        self.assertTrue(out[1]["content"].startswith("richiesta") and len(out[1]["content"]) > 10000)
        self.assertEqual(len(out[-1]["content"]), len("istruzione " + big))
        self.assertLess(len(out[-2]["content"]), 300)  # la cronologia intermedia viene accorciata
        self.assertEqual(len(out), 1 + 4)

    def test_drops_orphan_tool_results(self):
        messages = [{"role": "user", "content": "q"},
                    {"role": "assistant", "content": "", "tool_calls": [{"id": "old"}]},
                    {"role": "tool", "tool_call_id": "old", "content": "r"},
                    {"role": "user", "content": "u1"}, {"role": "user", "content": "u2"}]
        out = model_gateway.trim_messages(messages, max_history=3)
        self.assertFalse(any(m["role"] == "tool" for m in out))


class FakeCompletions:
    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []

    def create(self, model, messages, **kwargs):
        self.calls.append(model)
        action = self.behaviour[model]
        if isinstance(action, Exception):
            raise action
        message = SimpleNamespace(content=action, tool_calls=None)
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=2)
        response = SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)
        return SimpleNamespace(parse=lambda: response, headers={})


class FakeClaude:
    def __init__(self, content, stop_reason="end_turn"):
        self.content, self.stop_reason, self.requests = content, stop_reason, []

    def create(self, **request):
        self.requests.append(request)
        usage = SimpleNamespace(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0,
                                cache_creation_input_tokens=0)
        return SimpleNamespace(content=self.content, stop_reason=self.stop_reason, usage=usage)


class OrchestratorHelpersTest(unittest.TestCase):
    def test_parse_verdict_variants(self):
        self.assertTrue(orch.parse_verdict('{"approved": true, "feedback": "ok"}')["approved"])
        fenced = 'Ecco:\n```json\n{"approved": false, "feedback": "manca {x}"}\n```'
        self.assertEqual(orch.parse_verdict(fenced), {"approved": False, "feedback": "manca {x}"})
        prose = 'Nel codice c\'è {a: 1}. Verdetto: {"approved": "true", "feedback": "bene"}'
        self.assertTrue(orch.parse_verdict(prose)["approved"])
        self.assertFalse(orch.parse_verdict("non so")["approved"])

    def test_deep_merge(self):
        merged = orch.deep_merge({"a": {"b": 1, "c": 2}, "d": 1}, {"a": {"c": 3}, "e": 4})
        self.assertEqual(merged, {"a": {"b": 1, "c": 3}, "d": 1, "e": 4})

    def test_routes(self):
        self.assertEqual(orch.route_after_checks({"checks_failed": False}, 3), orch.QA)
        self.assertEqual(orch.route_after_checks({"checks_failed": True, "cycle": 2}, 3), orch.DEV)
        self.assertEqual(orch.route_after_checks({"checks_failed": True, "cycle": 3, "stalled": 3}, 3), orch.END)
        # Cicli con progressi non consumano il budget, fino al tetto di max_cycles * 3.
        self.assertEqual(orch.route_after_checks({"checks_failed": True, "cycle": 5, "stalled": 1}, 3), orch.DEV)
        self.assertEqual(orch.route_after_qa({"approved": False, "cycle": 9, "stalled": 0}, 3), orch.END)
        self.assertEqual(orch.route_after_qa({"approved": True, "pr_number": 5}, 3), orch.PUBLISHER)
        self.assertEqual(orch.route_after_qa({"approved": True, "pr_number": 0}, 3), orch.END)
        self.assertEqual(orch.route_after_qa({"approved": False, "cycle": 1}, 3), orch.PM)

    def test_qa_counts_progress_only_with_new_code(self):
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        state = {**orch.initial_state("t", "s"), "worktree": "/tmp", "base_sha": "a", "head_sha": "b",
                 "qa_seen_sha": "a", "stalled": 2, "test_report": {"passed": True}, "sonar_report": {}}
        nodes.config, nodes.prompts, nodes.qa_checklist, nodes.mobile_on = {}, {orch.QA: "QA"}, False, False
        with mock.patch.object(orch.workspace, "review_diff", return_value="diff"), \
                mock.patch.object(nodes, "past_lessons", return_value=("", []), create=True), \
                mock.patch.object(nodes, "skills_for", return_value="", create=True), \
                mock.patch.object(nodes, "ask", return_value='{"approved": false, "feedback": "manca X"}', create=True):
            update = nodes.qa(state)
            self.assertEqual(update["stalled"], 0)
            self.assertEqual(update["qa_seen_sha"], "b")
            again = nodes.qa({**state, **update})
            self.assertEqual(again["stalled"], 1)

    def test_qa_sees_the_original_task_not_only_the_step(self):
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        state = {**orch.initial_state("Crea navigate.py, transcript.py e visual.py", "s"), "worktree": "/tmp",
                 "base_sha": "a", "head_sha": "b", "dev_task": "Passo 1: navigate.py",
                 "test_report": {"passed": True}, "sonar_report": {}}
        nodes.config, nodes.prompts, nodes.qa_checklist, nodes.mobile_on = {}, {orch.QA: "QA"}, False, False
        asked = []
        with mock.patch.object(orch.workspace, "review_diff", return_value="diff"), \
                mock.patch.object(nodes, "past_lessons", return_value=("", []), create=True), \
                mock.patch.object(nodes, "skills_for", return_value="", create=True), \
                mock.patch.object(nodes, "ask", side_effect=lambda role, messages: asked.append(messages) or
                                  '{"approved": false, "feedback": "manca transcript.py"}', create=True):
            nodes.qa(state)
        self.assertIn("Crea navigate.py, transcript.py e visual.py", asked[0][-1]["content"])
        self.assertIn("Approva SOLO se il task originale è completo", asked[0][-1]["content"])

    def test_qa_approval_without_tests_is_turned_down_when_the_task_asks_for_them(self):
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        state = {**orch.initial_state("Aggiungi la funzione e i test unitari", "s"), "worktree": "/tmp",
                 "base_sha": "a", "head_sha": "b", "test_report": {"passed": True}, "sonar_report": {}}
        nodes.config, nodes.prompts, nodes.qa_checklist, nodes.mobile_on = {}, {orch.QA: "QA"}, False, False
        with mock.patch.object(orch.workspace, "review_diff", return_value="diff"), \
                mock.patch.object(orch.workspace, "missing_tests", return_value=True), \
                mock.patch.object(nodes, "past_lessons", return_value=("", []), create=True), \
                mock.patch.object(nodes, "skills_for", return_value="", create=True), \
                mock.patch.object(nodes, "ask", return_value='{"approved": true, "feedback": "ok"}', create=True):
            update = nodes.qa(state)
        self.assertFalse(update["approved"])
        self.assertIn("nessun file di test", update["feedback"])

    def test_ask_returns_empty_string_when_model_returns_none(self):
        """ask deve restituire stringa vuota se call_free_model restituisce None."""
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["memory"]["enabled"] = False
        nodes = orch.HouseNodes(config)
        with mock.patch.object(orch, "call_free_model", return_value=None):
            result = nodes.ask("developer", [{"role": "user", "content": "test"}])
        self.assertEqual(result, "")

    def test_initial_state_is_complete(self):
        state = orch.initial_state("task", "s1")
        self.assertEqual(set(state), set(orch.HouseState.__annotations__))
        self.assertEqual(state["branch"], "")

    def test_load_config_inherits_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "house-config.json").write_text('{"tests": {"command": "npm test"}}')
            with tempfile.TemporaryDirectory() as house, mock.patch.object(orch, "HOUSE_DIR", Path(house)):
                config = orch.load_config(Path(tmp))  # senza il house-config.json vero della macchina
        self.assertEqual(config["tests"], {"command": "npm test", "timeout": 600, "install": None})
        self.assertIn(orch.DEV, config["models"]["roles"])
        self.assertIsNone(config["mobile"]["setup_js"])

    def test_mobile_prompt_fills_fields_before_disabled_buttons(self):
        # Il QA si era fermato su "Comincia" disabilitato: deve scrivere nel campo prima del tap.
        self.assertIn("disabilitato", orch.MOBILE_PROMPT)
        self.assertIn("action=type", orch.MOBILE_PROMPT)


class CodeContextTest(unittest.TestCase):
    def test_small_whole_large_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "small.txt").write_text("piccolo\n")
            (root / "big.html").write_text("".join(f"riga {i}\n" for i in range(5000)) .replace(
                "riga 2500\n", "function esportaCSV() {}\n"))
            text = workspace.build_code_context(root, ["small.txt", "big.html"], ["esportaCSV"],
                                                whole_file_limit=1000, radius=5)
        self.assertIn("### FILE small.txt (intero)\npiccolo", text)
        self.assertIn("function esportaCSV() {}", text)
        self.assertIn("righe 2496-2506", text)
        self.assertNotIn("riga 100\n", text)


class GitWorkspaceTest(unittest.TestCase):
    def test_worktree_commit_and_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, wt = Path(tmp, "progetto"), Path(tmp, "runs/s1/worktree")
            project.mkdir()
            run = lambda *a: subprocess.run(a, cwd=project, check=True, capture_output=True)  # noqa: E731
            run("git", "init", "-q", "-b", "main")
            (project / "a.txt").write_text("uno\n")
            (project / "run.sh").write_text("echo ok\n")
            (project / "run.sh").chmod(0o755)
            run("git", "add", "-A")
            run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

            info = workspace.prepare_worktree(project, wt, "ai-house/s1", "main")
            self.assertTrue((wt / "a.txt").exists())
            (wt / "a.txt").write_text("due\n")
            (wt / "run.sh").write_text("echo ancora\n")
            (wt / "img.bin").write_bytes(b"\x89PNG\x00\xff")
            sha = workspace.commit_all(wt, "modifica")
            self.assertIsNotNone(sha)
            self.assertIsNone(workspace.commit_all(wt, "vuoto"))
            files = {f["path"]: f for f in workspace.changed_files(wt, info["base_sha"])}
            self.assertEqual(files["run.sh"]["mode"], "100755")
            self.assertEqual(files["img.bin"]["content"], b"\x89PNG\x00\xff")
            # La cartella del progetto dell'utente resta com'era.
            self.assertEqual((project / "a.txt").read_text(), "uno\n")

            self.assertTrue(workspace.run_tests(wt, "test -f a.txt")["passed"])
            failed = workspace.run_tests(wt, "echo rotto && exit 3")
            self.assertEqual((failed["passed"], failed["exit_code"]), (False, 3))
            self.assertIn("rotto", failed["output"])
            workspace.remove_worktree(project, wt)


class QaToolsTest(unittest.TestCase):
    def test_ui_elements(self):
        xml = ('<AppiumAUT><XCUIElementTypeApplication visible="true">'
               '<XCUIElementTypeButton label="Salva" visible="true" x="10" y="20" width="100" height="40"/>'
               '<XCUIElementTypeButton label="Nascosto" visible="false" x="0" y="0" width="1" height="1"/>'
               '<XCUIElementTypeOther visible="true" x="0" y="0" width="1" height="1"/>'
               '</XCUIElementTypeApplication></AppiumAUT>')
        self.assertEqual(qa_tools.ui_elements(xml), ["Button 'Salva' @ 60,40"])

    def test_sonar_skipped_without_project_key(self):
        ctx = qa_tools.ToolContext(project_path=Path("."), sonar={"project_key": None})
        self.assertTrue(qa_tools.test_code_quality_sonar(ctx)["passed"])

    def test_execute_tool_rejects_bad_arguments(self):
        ctx = qa_tools.ToolContext(project_path=Path("."))
        self.assertFalse(qa_tools.execute_tool("nessuno", "{}", ctx)["ok"])
        self.assertFalse(qa_tools.execute_tool("mobile_action_execute", "[1]", ctx)["ok"])
        self.assertFalse(qa_tools.execute_tool("mobile_action_execute", '{"inventato": 1}', ctx)["ok"])

    def test_font_non_none(self):
        self.assertIsNotNone(qa_tools._font(12))

    def test_font_works_without_size_parameter(self):
        # Patch ImageFont.load_default to a version without 'size' parameter
        original_load_default = qa_tools.ImageFont.load_default
        def load_default_no_size():
            return original_load_default()
        with mock.patch.object(qa_tools.ImageFont, "load_default", load_default_no_size):
            # Should not raise any exception
            font = qa_tools._font(12)
            self.assertIsNotNone(font)

    def test_setup_js_runs_after_page_load(self):
        calls = []
        driver = SimpleNamespace(get=lambda url: calls.append(("get", url)),
                                 execute_script=lambda js: calls.append(("js", js)) or "pronto")
        fake = SimpleNamespace(webdriver=SimpleNamespace(Remote=lambda *a, **k: driver),
                               options=SimpleNamespace(ios=SimpleNamespace(
                                   XCUITestOptions=lambda: SimpleNamespace(set_capability=lambda *a: None))))
        modules = {"appium": fake, "appium.webdriver": fake.webdriver,
                   "appium.options": fake.options, "appium.options.ios": fake.options.ios}
        mobile = {"web_url": "http://localhost:8080", "launch_wait_seconds": 0,
                  "setup_js": "document.querySelector('button').click(); return 'pronto'"}
        ctx = qa_tools.ToolContext(project_path=Path("."), mobile=mobile)

        def run(**kwargs):
            calls.clear()
            with mock.patch.dict(sys.modules, modules), mock.patch.dict(os.environ, {"IOS_SIMULATOR_UDID": "x"}), \
                    mock.patch.object(qa_tools.sistema, "nome", return_value="mac"), \
                    mock.patch.object(qa_tools, "_capture_and_analyze", return_value={"screen": "ok"}):
                try:
                    return qa_tools.interactive_mobile_test(ctx, "prova", **kwargs)
                finally:
                    qa_tools._driver = None

        result = run()
        # Prima legge il testo della schermata che lo script salta, poi esegue lo script.
        self.assertEqual(calls[0], ("get", "http://localhost:8080"))
        self.assertIn("innerText", calls[1][1])
        self.assertEqual(calls[2], ("js", mobile["setup_js"]))
        self.assertEqual(result["setup_result"], "pronto")
        self.assertEqual(result["skipped_screen"], "pronto")

        # skip_setup: il QA vuole vedere proprio la schermata saltata.
        result = run(skip_setup=True)
        self.assertEqual(calls, [("get", "http://localhost:8080")])
        self.assertNotIn("setup_result", result)

        del mobile["setup_js"]
        result = run()
        self.assertEqual(calls, [("get", "http://localhost:8080")])
        self.assertNotIn("setup_result", result)

    def test_pr_body_contains_reports(self):
        body = qa_tools._pr_body("Sintesi", {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 0},
                                 {"passed": True, "command": "npm test", "output": "42 verifiche"}, None)
        self.assertIn("**OK**", body)
        self.assertIn("`npm test`: **superati**", body)


class FullGraphTest(unittest.TestCase):
    """Il grafo intero con un finto gateway: SEARCH sbagliato, file intero chiesto nello stesso ciclo, approvazione."""

    def test_cycle_with_retry_then_approval(self):
        from langgraph.checkpoint.memory import MemorySaver
        from tests.recinto_finto import senza_recinto_se_la_casa_e_provvisoria

        dev_replies = iter([
            "FILE: a.txt\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n",
            "FILE: a.txt\n<<<<<<< SEARCH\n=======\nuno\nciao\n>>>>>>> REPLACE\n",  # file intero, come chiede la casa
        ])
        seen, dev_prompts = [], []

        def fake_model(messages, project_context=None, **kwargs):
            system = messages[0]["content"]
            if system.startswith("Sei il Product Manager"):
                seen.append("PM")
                return "Aggiungi a a.txt la riga ciao."
            if system.startswith("Scegli quali file"):
                seen.append("CTX")
                return '{"files": ["a.txt", "inventato.txt"], "keywords": ["uno"]}'
            if system.startswith("Sei lo sviluppatore"):
                seen.append("DEV")
                dev_prompts.append(messages[-1]["content"])
                self.assertIn("### FILE a.txt (intero)", messages[-1]["content"])
                return next(dev_replies)
            if system.startswith("Sei il Pentest_Agent"):
                seen.append("PENTEST")
                return '{"falle": []}'
            seen.append("QA")
            self.assertIn("+ciao", messages[-1]["content"])  # il QA vede il diff
            return '{"approved": true, "feedback": "ok"}'

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp, "progetto")
            project.mkdir()
            run = lambda *a: subprocess.run(a, cwd=project, check=True, capture_output=True)  # noqa: E731
            run("git", "init", "-q", "-b", "main")
            (project / "a.txt").write_text("uno\n")
            run("git", "add", "-A")
            run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")

            with mock.patch.object(orch, "HOUSE_DIR", Path(tmp, "casa-vuota")):  # niente house-config.json vero
                config = orch.load_config(project)
            config["tests"]["command"] = "grep -q uno a.txt"
            config["memory"]["enabled"] = False
            config["sonar"]["project_key"] = None
            config["github"]["enabled"] = False  # il test non deve toccare il GitHub vero della macchina
            state = orch.initial_state("Scrivi ciao", "s-test")
            state["run_dir"] = str(Path(tmp, "runs", "s-test"))

            saved, orch.call_free_model = orch.call_free_model, fake_model
            # Isolato dalla macchina: niente token veri e classify senza modello (task breve = semplice).
            isolated = mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "GH_TOKEN": "", "SONAR_TOKEN": ""})
            no_model_classify = mock.patch.object(orch.router, "classify", return_value="semplice")
            try:
                with isolated, no_model_classify, senza_recinto_se_la_casa_e_provvisoria(orch.HOUSE_DIR):
                    app = orch.build_graph(config).compile(checkpointer=MemorySaver())
                    final = app.invoke(state, {"configurable": {"thread_id": "s-test"}})
            finally:
                orch.call_free_model = saved

            self.assertEqual(seen, ["PM", "CTX", "DEV", "DEV", "PENTEST", "QA"])
            self.assertTrue(final["approved"])
            self.assertEqual(final["selection"]["files"], ["a.txt"])  # i file inventati vengono scartati
            self.assertEqual(final["cycle"], 1)  # il SEARCH sbagliato si richiede senza perdere il ciclo
            self.assertEqual(Path(final["worktree"], "a.txt").read_text(), "uno\nciao\n")
            self.assertEqual((project / "a.txt").read_text(), "uno\n")  # il progetto vero non si tocca
            self.assertIn("Riscrivi PER INTERO", dev_prompts[1])  # dopo un SEARCH sbagliato si chiede il file intero
            workspace.remove_worktree(project, Path(final["worktree"]))


class MemoryTest(unittest.TestCase):
    def test_disabled_memory_is_silent(self):
        from tools import memory
        self.assertEqual(memory.recall({"enabled": False}, "p", "q"), [])
        self.assertFalse(memory.remember({"enabled": False}, "p", {"session": "s"}))

    def test_summary(self):
        from tools import memory
        text = memory.session_summary({"task": "CSV", "approved": True, "cycle": 2,
                                       "selection": {"files": ["a.js"]}})
        self.assertIn("Esito: approvato dopo 2 cicli", text)
        self.assertIn("a.js", text)


class ClosestSnippetTest(unittest.TestCase):
    def test_points_to_real_lines(self):
        text = "uno\ndue\nfunction calcola(a, b) {\n  return a + b;\n}\ntre\n"
        hint = workspace.closest_snippet(text, "function calcola(a,b) {\n  return a+b;\n}\n")
        self.assertIn("function calcola(a, b) {", hint)
        self.assertIn("return a + b;", hint)


class HallucinatedSearchTest(unittest.TestCase):
    def test_missing_code_shows_outline(self):
        text = "import os\n\ndef serve():\n    pass\n\nclass Office:\n    pass\n"
        hint = workspace.closest_snippet(text, "zzz qqq inesistente()\n", python=True)
        self.assertIn("3: def serve():", hint)
        self.assertIn("6: class Office:", hint)

    def test_message_is_plain_italian(self):
        one = orch.describe_rejected(1, 1)
        self.assertIn("non ho trovato", one)
        self.assertNotIn("blocchi", one)
        self.assertIn("1 modifiche su 4", orch.describe_rejected(1, 4))

    def test_rewrite_limit_is_realistic(self):
        self.assertLessEqual(orch.REWRITE_MAX_LINES, 600)


class ReadRequestsTest(unittest.TestCase):
    def test_outline_and_requests(self):
        text = "x\n" * 5 + "function calcola(a) {\n  return a;\n}\n" + "y\n" * 5 + "## Titolo\n"
        outline = workspace.file_outline(text)
        self.assertIn("6: function calcola(a) {", outline)
        self.assertIn("14: ## Titolo", outline)
        reqs = workspace.read_requests("LEGGI: a.js righe 6-8\nCERCA: `a.js`: return a")
        self.assertEqual(reqs, [("read", "a.js", 6, 8), ("search", "a.js", "return a")])
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.js").write_text(text)
            got = workspace.fulfil_requests(Path(tmp), reqs + [("read", "../fuori", 1, 2)])
        self.assertIn("### FILE a.js righe 6-8\nfunction calcola(a) {\n  return a;\n}", got)
        self.assertIn("../fuori: percorso fuori dal progetto", got)


class EvidenceTest(unittest.TestCase):
    def test_missing_evidence(self):
        seen = "StaticText 'Funziona anche  senza rete' @ 10,20\nButton 'Comincia' @ 1,2"
        ok = '{"approved": true, "feedback": "ok", "evidence": ["funziona anche senza rete"]}'
        bad = '{"approved": true, "feedback": "ok", "evidence": ["Testo inventato"]}'
        none = '{"approved": true, "feedback": "ok"}'
        self.assertEqual(orch.missing_evidence(ok, seen), [])
        self.assertEqual(orch.missing_evidence(bad, seen), ["Testo inventato"])
        self.assertIsNone(orch.missing_evidence(none, seen))


class SecretsTest(unittest.TestCase):
    def test_finds_keys_but_not_common_false_positives(self):
        diff = ("diff --git a/app.js b/app.js\n--- a/app.js\n+++ b/app.js\n@@ -3,0 +4,6 @@\n"
                '+const api_key = "abcd1234abcd1234abcd";\n'
                "+let token_count = 0;\n"
                '+const password = "corta";\n'
                '+const API_KEY = "your-api-key-here-please";\n'
                '+headers.Authorization = "Bearer " + token;\n'
                "+const k = 'ghp_" + "a" * 36 + "';\n"
                "--- a/old.txt\n+++ /dev/null\n@@ -1 +0,0 @@\n-sk-" + "x" * 30 + "\n")
        found = workspace.find_secrets(diff)
        self.assertEqual([(f["file"], f["line"]) for f in found], [("app.js", 4), ("app.js", 9)])
        self.assertNotIn("abcd1234", orch.secrets_feedback(found))  # il valore non si ripete mai


class QuickChecksTest(unittest.TestCase):
    """Segreti, lint e typecheck in Controlli_Automatici, prima dei test."""

    def make(self, tmp, before: str, after: str, **checks):
        project = Path(tmp, "p")
        project.mkdir()
        run = lambda *a: subprocess.run(a, cwd=project, check=True, capture_output=True)  # noqa: E731
        run("git", "init", "-q", "-b", "main")
        (project / "a.js").write_text(before)
        run("git", "add", "-A")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
        base = workspace.git(project, "rev-parse", "HEAD").strip()
        (project / "a.js").write_text(after)
        head = workspace.commit_all(project, "modifica")
        config = orch.load_config(project)
        config["tests"]["command"] = "false"  # se si arriva ai test il ciclo si ferma lì
        config["sonar"]["project_key"] = None
        config["checks"].update(checks)
        nodes = orch.HouseNodes(config)
        state = {**orch.initial_state("t", "s"), "worktree": str(project), "base_sha": base, "head_sha": head,
                 "cycle": 1}
        return nodes, state

    def test_secret_blocks_before_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodes, state = self.make(tmp, "uno\n", 'uno\nconst api_key = "abcd1234abcd1234abcd";\n')
            out = nodes.checks(state)
        self.assertTrue(out["checks_failed"])
        self.assertIn("a.js:2", out["feedback"])
        self.assertNotIn("abcd1234abcd", out["feedback"])
        self.assertNotIn("Test", out["feedback"])

    def test_lint_fails_only_if_it_passed_before(self):
        lint = "grep -Hn TODO a.js && exit 1 || exit 0"  # scrive «a.js:2:TODO»: avviso nel file toccato
        with tempfile.TemporaryDirectory() as tmp:
            nodes, state = self.make(tmp, "uno\n", "uno\nTODO\n", lint=lint)
            state["baseline_checks"] = {"lint": True}
            out = nodes.checks(state)
            self.assertIn("Lint `grep -Hn TODO a.js && exit 1 || exit 0` fallito", out["feedback"])
            state["baseline_checks"] = {"lint": False}  # falliva già: blocca lo stesso, va corretto
            out = nodes.checks(state)
            self.assertIn("Lint `grep -Hn TODO a.js && exit 1 || exit 0` fallito", out["feedback"])
            self.assertIn("c'erano già", out["feedback"])

    def test_defaults_skip_lint_and_typecheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodes, state = self.make(tmp, "uno\n", "due\n")
            self.assertIsNone(nodes.quick_checks(state, Path(state["worktree"])))

    def test_missing_checks_explain_themselves_in_plain_italian(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodes, state = self.make(tmp, "uno\n", "due\n")
            command, note = nodes.check_command("lint", Path(state["worktree"]))
            self.assertIsNone(command)
            self.assertIn("il progetto non ne ha uno", note)
            self.assertIn("Non è un errore", note)


class QaChecklistTest(unittest.TestCase):
    def test_only_critical_or_high_issues_reject(self):
        medium = ('{"approved": false, "feedback": "piccole cose", "issues": [{"gravita": "MEDIO", '
                  '"problema": "a.js:3 nome poco chiaro"}, {"gravita": "BASSO", "problema": "spazi"}]}')
        verdict = orch.parse_verdict(medium, severities=True)
        self.assertTrue(verdict["approved"])
        self.assertTrue(verdict["downgraded"])
        self.assertIn("MEDIO: a.js:3 nome poco chiaro", verdict["notes"])

        high = ('{"approved": false, "feedback": "bug", "issues": [{"gravita": "ALTO", "problema": "x"}, '
                '{"gravita": "BASSO", "problema": "y"}]}')
        self.assertFalse(orch.parse_verdict(high, severities=True)["approved"])
        inline = '{"approved": false, "feedback": "CRITICO: XSS nel titolo"}'
        self.assertFalse(orch.parse_verdict(inline, severities=True)["approved"])

        old = '{"approved": false, "feedback": "manca il pulsante"}'  # senza gravità: come prima
        self.assertFalse(orch.parse_verdict(old, severities=True)["approved"])
        self.assertFalse(orch.parse_verdict(medium)["approved"])  # checklist spenta: come prima

    def test_checklist_in_qa_prompt_within_budget(self):
        self.assertLessEqual(len(orch.QA_CHECKLIST), 1500)
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["memory"]["enabled"] = False
        nodes = orch.HouseNodes(config)
        prompts = []

        def fake(messages, project_context=None, **kwargs):
            prompts.append(messages[0]["content"])
            return '{"approved": false, "feedback": "x", "issues": [{"gravita": "BASSO", "problema": "x"}]}'

        # Una cartella vuota e sua: nella provvisoria di tutti ci sono i depositi git delle altre prove (B86).
        lavoro = tempfile.TemporaryDirectory()
        self.addCleanup(lavoro.cleanup)
        state = {**orch.initial_state("t", "s"), "worktree": lavoro.name, "base_sha": "HEAD",
                 "test_report": {"skipped": "no"}, "sonar_report": {"skipped": "no"}}
        with mock.patch.object(orch, "call_free_model", fake):
            first = nodes.qa(state)  # nessun bug aperto: i problemi minori tornano al Developer
            self.assertFalse(first["approved"])
            self.assertEqual(first["notes_rounds"], 1)
            self.assertIn("- BASSO: x", first["feedback"])
            out = nodes.qa({**state, "notes_rounds": orch.NOTES_ROUNDS})  # giri finiti: passa con note
            self.assertTrue(out["approved"])
            self.assertEqual(out["qa_notes"], "- BASSO: x")
            nodes.qa_checklist = False
            self.assertFalse(nodes.qa(state)["approved"])
        self.assertIn("Checklist di revisione", prompts[0])
        self.assertNotIn("Checklist di revisione", prompts[2])


class FakeLessons:
    """Collezione Chroma finta: due testi sono "vicini" se condividono metà delle parole."""

    def __init__(self):
        self.rows: dict = {}

    @staticmethod
    def distance(a: str, b: str) -> float:
        wa, wb = set(a.lower().split()), set(b.lower().split())
        return 0.2 if len(wa & wb) * 2 >= max(len(wa), len(wb)) else 1.5

    def query(self, query_texts, n_results, where=None, include=None):
        project = where.get("progetto") or where["$and"][0]["progetto"]
        least = where["$and"][1]["confidenza"]["$gte"] if "$and" in where else 0
        rows = sorted(((self.distance(query_texts[0], doc), i, doc, meta) for i, (doc, meta) in self.rows.items()
                       if meta["progetto"] == project and meta["confidenza"] >= least))[:n_results]
        return {"ids": [[r[1] for r in rows]], "documents": [[r[2] for r in rows]],
                "metadatas": [[r[3] for r in rows]], "distances": [[r[0] for r in rows]]}

    def add(self, ids, documents, metadatas):
        self.rows.update({i: (d, dict(m)) for i, d, m in zip(ids, documents, metadatas)})

    def update(self, ids, metadatas):
        for i, m in zip(ids, metadatas):
            self.rows[i] = (self.rows[i][0], dict(m))


class LessonsTest(unittest.TestCase):
    def setUp(self):
        from tools import memory
        self.memory, self.fake = memory, FakeLessons()
        self.saved = dict(memory._collections), memory._disabled
        memory._collections[memory.LESSONS], memory._disabled = self.fake, False
        self.cfg = {"enabled": True, "url": "http://finto:8000"}

    def tearDown(self):
        self.memory._collections.clear()
        self.memory._collections.update(self.saved[0])
        self.memory._disabled = self.saved[1]

    def test_same_lesson_twice_is_strengthened_not_duplicated(self):
        lesson = {"quando": "si esporta in CSV", "lezione": "usa il punto e virgola come separatore"}
        self.assertEqual(self.memory.save_lesson(self.cfg, "p", lesson, "s1"), "nuova")
        same = {"quando": "si esporta in CSV", "lezione": "usa il punto e virgola come separatore per Excel"}
        self.assertEqual(self.memory.save_lesson(self.cfg, "p", same, "s2"), "rafforzata")
        self.assertEqual(len(self.fake.rows), 1)
        (lesson_id, (_doc, meta)), = self.fake.rows.items()
        self.assertEqual((meta["visti"], meta["confidenza"], meta["ultima_sessione"]), (2, 0.6, "s2"))
        # Data alla sessione e l'errore si ripete: la confidenza scende
        self.assertEqual(self.memory.save_lesson(self.cfg, "p", same, "s3", [lesson_id]), "smentita")
        self.assertEqual(self.fake.rows[lesson_id][1]["confidenza"], 0.5)
        self.assertEqual(self.memory.save_lesson(self.cfg, "altro", same, "s4"), "nuova")  # progetti separati

    def test_weak_lessons_are_not_used(self):
        self.memory.save_lesson(self.cfg, "p", {"quando": "a", "lezione": "b c d"}, "s1")
        next(iter(self.fake.rows.values()))[1]["confidenza"] = 0.2
        self.assertEqual(self.memory.lessons(self.cfg, "p", "a b c d"), [])

    def test_learn_from_failures_with_fake_model(self):
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["memory"].update(self.cfg)
        state = {**orch.initial_state("CSV", "s1"), "conversation": [
            {"agent": orch.CHECKS, "content": "Ciclo bloccato.\nTest falliti: separatore sbagliato"},
            {"agent": orch.QA, "content": '{"approved": false, "feedback": "manca l\'intestazione"}'}]}
        asked = []

        def fake(messages, project_context=None, **kwargs):
            asked.append(messages[-1]["content"])
            return ('Ecco:\n```json\n[{"quando": "si esporta in CSV", "lezione": "usa il punto e virgola"}, '
                    '{"quando": "si scrive un CSV", "lezione": "' + "x" * 400 + '"}, {"lezione": "senza quando"}, '
                    '{"quando": "a", "lezione": "b"}, {"quando": "c", "lezione": "d"}]\n```')

        with mock.patch.object(orch, "call_free_model", fake):
            saved = orch.learn(config, state)
            self.assertEqual(orch.learn(config, orch.initial_state("ok", "s2")), [])  # niente errori, niente chiamata
        self.assertEqual(len(asked), 1)
        self.assertIn("separatore sbagliato", asked[0])
        self.assertIn("manca l'intestazione", asked[0])
        self.assertEqual(len(saved), 2)  # al massimo 3 elementi letti, quello senza "quando" scartato
        self.assertTrue(all(len(doc) <= 200 for doc, _ in self.fake.rows.values()))

    def test_lessons_block_has_a_ceiling(self):
        for word in ("alfa", "beta", "gamma"):  # tre lezioni diverse, quasi 200 caratteri l'una
            self.memory.save_lesson(self.cfg, "p", {"quando": word, "lezione": word[0] * 180}, "s")
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["memory"].update(self.cfg)
        config["project"]["name"] = "p"
        block, ids = orch.HouseNodes(config).past_lessons({}, "alfa beta gamma", orch.DEV)
        self.assertLessEqual(len(block), orch.LESSONS_MAX_CHARS)
        self.assertEqual(len(ids), 3)  # tre righe da circa 200 caratteri stanno negli 800
        self.assertIn("Lezioni da sessioni passate", block)


class SkillsTest(unittest.TestCase):
    def write(self, folder: Path, name: str, text: str) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.md").write_text(text)

    def test_parse_and_house_wins(self):
        from tools import skills
        with tempfile.TemporaryDirectory() as tmp:
            house, project = Path(tmp, "house"), Path(tmp, "progetto", "skills")
            self.write(house, "a", "---\nname: a\ndescription: casa\nroles:\n  - QA\n  - Developer_Agent\n---\nregola casa")
            self.write(house, "rotta", "niente frontmatter")
            self.write(project, "a", "---\nname: a\ndescription: progetto\nroles: [QA_Agent]\n---\nregola progetto")
            loaded = skills.load([house, project, Path(tmp, "manca")], house)
        self.assertEqual(list(loaded), ["a"])
        self.assertEqual((loaded["a"]["description"], loaded["a"]["roles"], loaded["a"]["body"]),
                         ("casa", ["QA", "Developer_Agent"], "regola casa"))

    def test_security_task_reaches_developer_and_qa_not_pm(self):
        from tools import skills
        house = skills.load([HOUSE / "skills"])
        self.assertIn("sicurezza-web", house)
        task = "Proteggi il titolo del progetto da XSS e valida gli input"
        for role, expected in ((orch.DEV, True), (orch.QA, True), (orch.PM, False)):
            names = [s["name"] for s in skills.select(house, task, role)]
            self.assertEqual("sicurezza-web" in names, expected, role)
        self.assertTrue(all(len(s["body"]) <= 1500 for s in house.values()))

    def test_chroma_ranking_and_reindex_only_changes(self):
        from tools import memory, skills

        class Fake:
            def __init__(self):
                self.docs, self.added = {}, 0

            def get(self, ids):
                return {"ids": [i for i in ids if i in self.docs]}

            def add(self, ids, documents, metadatas):
                self.added += len(ids)
                self.docs.update(zip(ids, documents))

            def query(self, query_texts, n_results, where, include):
                rows = sorted((0.5 if "sicurezza" in d.lower() else 1.6, i) for i, d in self.docs.items())
                return {"ids": [[i for _, i in rows]], "distances": [[d for d, _ in rows]]}

        fake = Fake()
        saved = dict(memory._collections), memory._disabled
        memory._collections[skills.COLLECTION], memory._disabled = fake, False
        try:
            house = skills.load([HOUSE / "skills"])
            cfg = {"enabled": True, "url": "http://finto:8000"}
            first = skills.select(house, "qualsiasi", orch.DEV, memory_cfg=cfg)
            skills.select(house, "qualsiasi", orch.QA, memory_cfg=cfg)
            skills.select(house, "qualsiasi", orch.PM, memory_cfg=cfg)
        finally:
            memory._collections.clear()
            memory._collections.update(saved[0])
            memory._disabled = saved[1]
        self.assertEqual([s["name"] for s in first], ["sicurezza-web"])  # html-singolo-file è troppo lontana
        self.assertEqual(fake.added, len(house))  # ogni skill indicizzata una volta sola

    def test_parse_no_frontmatter(self):
        """Testa che parse ritorni None su file senza frontmatter iniziale"""
        from tools import skills
        content = "Questo è un file senza frontmatter"
        result = skills.parse(content)
        self.assertIsNone(result)

    def test_parse_with_frontmatter_and_body(self):
        """Testa che parse estragga correttamente i campi da un file con frontmatter e corpo"""
        from tools import skills
        content = """---
name: Test Skill
description: Questa è una skill di test
roles: [Test, QA]
---
Questo è il corpo della skill
"""
        result = skills.parse(content)
        self.assertEqual(result["name"], "Test Skill")
        self.assertEqual(result["description"], "Questa è una skill di test")
        self.assertEqual(result["roles"], ["Test", "QA"])
        self.assertEqual(result["body"], "Questo è il corpo della skill")
        self.assertIsNotNone(result["hash"])
class SkillsTest(unittest.TestCase):  # type: ignore[no-redef]
    def test_skill_files_have_required_fields(self):
        from tools import skills
        house = skills.load([HOUSE / "skills"])
        for name in ('brainstorming', 'debugging-sistematico', 'test-prima', 'verifica-prima-di-chiudere',
                     'frontend-impeccabile', 'html-singolo-file'):
            skill = house[name]
            self.assertIn('name', skill)
            self.assertIn('description', skill)
            self.assertIn('roles', skill)
            self.assertIsInstance(skill['roles'], list)
            self.assertTrue(len(skill['roles']) > 0)

    def test_select_skills_with_chroma_ranking(self):
        from tools import skills
        house = skills.load([HOUSE / "skills"])
        query = "proteggi il titolo del progetto da XSS"
        role = "Developer_Agent"
        memory_cfg = {"enabled": True, "url": "http://finto:8000"}
        selected = skills.select(house, query, role, memory_cfg=memory_cfg)
        self.assertIsNotNone(selected)
        self.assertIsInstance(selected, list)
        self.assertGreater(len(selected), 0)

    def test_select_skills_without_chroma_ranking(self):
        from tools import skills
        house = skills.load([HOUSE / "skills"])
        query = "Proteggi il titolo del progetto da XSS e valida gli input"
        role = "Developer_Agent"
        memory_cfg = None
        selected = skills.select(house, query, role, memory_cfg=memory_cfg)
        self.assertIsNotNone(selected)
        self.assertIsInstance(selected, list)
        self.assertGreater(len(selected), 0)

    def test_load_frontend_skills(self):
        from tools import skills
        house = skills.load([HOUSE / "skills"])
        frontend_skills = ['frontend-impeccabile']
        for name in frontend_skills:
            skill = house[name]
            self.assertEqual(skill['name'], name)
            self.assertGreater(len(skill['description']), 0)
            self.assertEqual(skill['roles'], ['Developer_Agent', 'QA_Agent'])

    def test_render_ceiling_and_skills_dropped_before_code(self):
        from tools import skills
        long = [{"name": f"s{i}", "body": "\n".join(["- regola lunga " + "x" * 60] * 30)} for i in range(2)]
        self.assertLessEqual(len(skills.render(long, 2000)), 2000)
        self.assertEqual(skills.render([], 2000), "")

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "a.txt").write_text("uno\n")
            config = orch.load_config(project)
            config["memory"]["enabled"] = False
            config["skills"]["dirs"] = [str(HOUSE / "skills")]
            nodes = orch.HouseNodes(config)
            calls = []

            def fake(messages, project_context=None, **kwargs):
                calls.append(messages)
                if len(calls) == 1:
                    raise model_gateway.AllModelsFailed("413 too large")
                return "nessuna modifica"

            state = {**orch.initial_state("t", "s"), "worktree": tmp, "dev_task": "Proteggi da XSS gli input",
                     "selection": {"files": ["a.txt"], "keywords": []}, "cycle": 1}
            with mock.patch.object(orch, "call_free_model", fake):
                nodes.developer(state)
        has_skills = lambda msgs: any(m["content"].startswith("Skill da seguire") for m in msgs)  # noqa: E731
        self.assertTrue(has_skills(calls[0]))
        self.assertFalse(has_skills(calls[1]))  # contesto dimezzato: via le skill, il codice resta
        self.assertIn("### FILE a.txt", calls[1][-1]["content"])


class ProjectConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name, "Negozio")
        self.project.mkdir()
        self.env = mock.patch.dict(os.environ, {"SONAR_TOKEN": ""})  # niente rete verso SonarCloud
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True)

    def test_node_project_with_git_remote(self):
        (self.project / "package.json").write_text(
            '{"description": "Un negozio", "scripts": {"test": "jest", "verifica": "npm test", "lint": "eslint ."}}')
        (self.project / "tsconfig.json").write_text("{}")
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "git@github.com:gian1191/Negozio.git")
        config = project_config.infer_config(self.project)
        self.assertEqual(config["project"], {"name": "Negozio", "description": "Un negozio"})
        self.assertEqual(config["tests"]["command"], "npm run verifica")
        self.assertEqual(config["checks"], {"lint": "npm run lint", "typecheck": "npx tsc --noEmit"})
        self.assertEqual(config["github"]["repo"], "gian1191/Negozio")
        self.assertEqual(config["github"]["base_branch"], "main")
        # Le parti di Pianificatore dell'esempio non passano al nuovo progetto, i modelli sì.
        self.assertEqual(config["workflow"]["protected_paths"], [])
        self.assertIsNone(config["sonar"]["project_key"])
        self.assertFalse(config["mobile"]["enabled"])
        self.assertTrue(config["models"]["chain"])
        self.assertFalse(config["models"]["anthropic"]["enabled"])  # solo modelli gratuiti

    def test_python_project_and_sonar_properties(self):
        (self.project / "pyproject.toml").write_text('[project]\ndescription = "API"\n[tool.ruff]\n[tool.mypy]\n')
        (self.project / "tests").mkdir()
        (self.project / "sonar-project.properties").write_text("sonar.projectKey=org_negozio\n")
        config = project_config.infer_config(self.project, repo="gian1191/Negozio")
        self.assertEqual(config["tests"]["command"], "python -m unittest discover -s tests")
        self.assertEqual(config["checks"], {"lint": "ruff check .", "typecheck": "mypy ."})
        self.assertEqual(config["sonar"]["project_key"], "org_negozio")
        self.assertEqual(config["github"]["repo"], "gian1191/Negozio")

    def test_readme_description_and_nothing_found(self):
        (self.project / "README.md").write_text("# Negozio\n\n![logo](x.png)\n\nVende cose\nonline.\n")
        config = project_config.infer_config(self.project)
        self.assertEqual(config["project"]["description"], "Vende cose online.")
        self.assertIsNone(config["tests"]["command"])
        self.assertEqual(config["checks"], {"lint": None, "typecheck": None})

    def test_sonar_key_found_in_lowercase_and_reasons_when_missing(self):
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "git@github.com:gian1191/Negozio.git")
        # senza token: spiega cosa manca
        config = project_config.infer_config(self.project)
        self.assertIn("SONAR_TOKEN", config["sonar"]["note"])
        # con token: la chiave esatta non c'è, quella in minuscolo sì
        known = {"gian1191_negozio"}
        fake = lambda endpoint, params: ({"component": {}} if params.get("component") in known else None)
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "x"}), mock.patch.object(project_config, "_sonar_get", fake):
            config = project_config.infer_config(self.project)
            self.assertEqual(config["sonar"]["project_key"], "gian1191_negozio")
            self.assertNotIn("note", config["sonar"])
            known.clear()
            config = project_config.infer_config(self.project)
            self.assertIsNone(config["sonar"]["project_key"])
            self.assertIn("Analyze new project", config["sonar"]["note"])

    def test_no_repo_explains_and_root_test_files_are_detected(self):
        (self.project / "test_app.py").write_text("")
        (self.project / "requirements.txt").write_text("flask\n")
        config = project_config.infer_config(self.project)
        self.assertEqual(config["tests"]["command"], "python -m unittest discover -p 'test_*.py'")
        self.assertIn("repository GitHub", config["sonar"]["note"])

    def test_ensure_config_writes_once_and_load_config_reads_it(self):
        (self.project / "package.json").write_text('{"scripts": {"test": "jest"}}')
        (self.project / "app.js").write_text("")  # progetto che ha già codice: la regola dei nuovi non lo tocca
        with mock.patch.object(project_config, "HOUSE_DIR", self.project / "casa"):  # non scrive nel ricordo vero
            self.assertIsNotNone(project_config.ensure_config(self.project))
            self.assertIsNone(project_config.ensure_config(self.project))  # un file esistente non si tocca
        config = orch.load_config(self.project)
        self.assertEqual(config["tests"]["command"], "npm test")
        self.assertEqual(config["checks"]["timeout"], 300)  # il resto dai DEFAULTS


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()


class TersePromptTest(unittest.TestCase):
    """Test per terse_prompt applicato ai prompt di sistema."""

    def setUp(self):
        self.agents = {
            "Product_Manager": "PM system prompt",
            "Context_Builder": "CB system prompt",
            "Developer_Agent": "DA system prompt",
            "QA_Agent": "QA system prompt",
            "Researcher": "Researcher system prompt"
        }
        self.base_models = {
            "chain": ["model1"],
            "vision_chain": ["model1"],
            "roles": {
                "Product_Manager": {"context_window": 4000},
                "Context_Builder": {"context_window": 4000},
                "Developer_Agent": {"context_window": 4000},
                "QA_Agent": {"context_window": 4000},
                "Researcher": {"context_window": 4000}
            }
        }

    def _make_config(self, terse: bool) -> dict:
        config = {
            "agents": self.agents.copy(),
            "models": {**self.base_models, "terse_output": terse},
            "project": {"name": "Test", "description": "Test", "language": "it", "path": "."},
            "github": {"enabled": False},
            "workflow": {"apply_patches": False, "qa_checklist": True},
            "mobile": {"enabled": False},
            "skills": {"enabled": False}
        }
        return config

    def test_terse_output_true_adds_style_line_to_four_roles(self):
        """Con terse_output=true i quattro ruoli hanno la riga di stile, Researcher no."""
        config = self._make_config(True)
        nodes = orch.HouseNodes(config)
        style_line = "Stile: risposte telegrafiche, niente preamboli, niente ripetizioni del task, solo il necessario."
        for role in ("Product_Manager", "Context_Builder", "Developer_Agent", "QA_Agent"):
            self.assertTrue(nodes.prompts[role].endswith(style_line), f"{role} deve finire con la riga di stile")
        self.assertFalse(nodes.prompts["Researcher"].endswith(style_line), "Researcher non deve cambiare")

    def test_terse_output_false_leaves_all_prompts_unchanged(self):
        """Con terse_output=false nessun prompt viene modificato."""
        config = self._make_config(False)
        nodes = orch.HouseNodes(config)
        for role, original in self.agents.items():
            self.assertEqual(nodes.prompts[role], original, f"{role} deve restare identico")

    def test_terse_output_missing_key_leaves_all_prompts_unchanged(self):
        """Senza la chiave terse_output, nessun prompt cambia."""
        config = {
            "agents": self.agents.copy(),
            "models": self.base_models,  # senza terse_output
            "project": {"name": "Test", "description": "Test", "language": "it", "path": "."},
            "github": {"enabled": False},
            "workflow": {"apply_patches": False, "qa_checklist": True},
            "mobile": {"enabled": False},
            "skills": {"enabled": False}
        }
        nodes = orch.HouseNodes(config)
        for role, original in self.agents.items():
            self.assertEqual(nodes.prompts[role], original, f"{role} non deve cambiare senza terse_output")

    def test_exhausted_providers_put_their_models_at_the_back(self):
        body = json.dumps({"providers": [{"platform": "cloudflare", "status": "rate_limited",
                                          "resume_at": "2099-01-01T00:00:00Z"},
                                         {"platform": "nvidia", "status": "healthy"}]}).encode()
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        saved = dict(model_gateway._model_provider)
        model_gateway._model_provider.clear()
        model_gateway._model_provider.update({"qwq-32b": "cloudflare", "nemotron": "nvidia"})
        model_gateway._cooldown_until.clear()
        try:
            with mock.patch.dict(os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}), \
                    mock.patch.object(model_gateway.urllib.request, "urlopen", return_value=response), \
                    mock.patch.object(model_gateway, "_save_cooldowns"):
                paused = model_gateway.refresh_provider_status(force=True)
            self.assertEqual(paused, ["qwq-32b"])
            self.assertGreater(model_gateway._cooldown_until["qwq-32b"], 4e9)
            self.assertNotIn("nemotron", model_gateway._cooldown_until)
        finally:
            model_gateway._model_provider.clear()
            model_gateway._model_provider.update(saved)
            model_gateway._cooldown_until.clear()


def _modulo_ios():
    """check_ios_simulator vive in scripts/: lo si carica dal file, senza toccare sys.path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_ios_simulator", HOUSE / "scripts" / "check_ios_simulator.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class CheckIosSimulatorTest(unittest.TestCase):
    """Test per check_ios_simulator.upsert_env con validazione del percorso ENV_PATH."""

    def test_upsert_env_inside_house_folder(self):
        """Percorso dentro la cartella della house: il file viene scritto con le chiavi."""
        check_ios_simulator = _modulo_ios()

        # Crea un file temporaneo dentro la cartella della house
        house_folder = Path(__file__).resolve().parent.parent
        with tempfile.NamedTemporaryFile(dir=house_folder, delete=False, suffix=".env.prova") as tmp:
            tmp_path = Path(tmp.name)
        self.addCleanup(tmp_path.unlink, missing_ok=True)

        # Patch ENV_PATH per puntare al file temporaneo
        with mock.patch.object(check_ios_simulator, "ENV_PATH", tmp_path):
            check_ios_simulator.upsert_env({"IOS_SIMULATOR_UDID": "abc-123", "IOS_SIMULATOR_NAME": "iPhone 15"})

        # Verifica che il file sia stato scritto con le chiavi corrette
        content = tmp_path.read_text()
        self.assertIn("IOS_SIMULATOR_UDID=abc-123", content)
        self.assertIn("IOS_SIMULATOR_NAME=iPhone 15", content)

    def test_upsert_env_outside_house_folder_raises(self):
        """Percorso in una cartella temporanea di sistema: ValueError."""
        check_ios_simulator = _modulo_ios()

        # Crea una cartella temporanea di sistema (fuori dalla house)
        with tempfile.TemporaryDirectory() as tmpdir:
            outside_path = Path(tmpdir) / ".env"

            # Patch ENV_PATH per puntare fuori dalla house
            with mock.patch.object(check_ios_simulator, "ENV_PATH", outside_path):
                with self.assertRaises(ValueError) as cm:
                    check_ios_simulator.upsert_env({"IOS_SIMULATOR_UDID": "abc-123"})

            self.assertEqual(str(cm.exception), "Il file .env deve stare nella cartella della house")
