"""Test dell'ufficio virtuale: registro eventi su disco, server su una porta libera, nessun browser."""

import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))

from tests.nel_recinto import serve_fuori_dal_recinto  # noqa: E402
from tools import visual_office  # noqa: E402


class TestVisualOffice(unittest.TestCase):
    def test_office_js_catch(self):
        # Verifica che le funzioni in office.js abbiano il catch
        with open('templates/office/office.js', 'r') as file:
            content = file.read()
            self.assertIn('.catch((err) => console.error(err))', content)
    """Test per visual_office.py"""

    def test_avatar_of_contains_default_roles(self):
        """Verifica che AVATAR_OF contenga i ruoli di default"""
        expected_roles = [
            "Product_Manager", "Ricercatore", "Context_Builder", "Developer_Agent",
            "GitHub_Publisher", "Controlli_Automatici", "QA_Agent"
        ]
        for role in expected_roles:
            self.assertIn(role, visual_office.AVATAR_OF, f"Ruolo {role} mancante in AVATAR_OF")

    def test_start_text_contains_default_roles(self):
        """Verifica che START_TEXT contenga i ruoli di default"""
        expected_roles = [
            "Product_Manager", "Ricercatore", "Context_Builder", "Developer_Agent",
            "GitHub_Publisher", "Controlli_Automatici", "QA_Agent"
        ]
        for role in expected_roles:
            self.assertIn(role, visual_office.START_TEXT, f"Ruolo {role} mancante in START_TEXT")

    def test_node_label_contains_default_roles(self):
        """Verifica che NODE_LABEL contenga i ruoli di default"""
        expected_roles = [
            "Product_Manager", "Ricercatore", "Context_Builder", "Developer_Agent",
            "GitHub_Publisher", "Controlli_Automatici", "QA_Agent"
        ]
        for role in expected_roles:
            self.assertIn(role, visual_office.NODE_LABEL, f"Ruolo {role} mancante in NODE_LABEL")

    def test_developer_agent_start_text_unchanged(self):
        """Verifica che START_TEXT['Developer_Agent'] sia ancora 'Scrivo il codice…'"""
        self.assertEqual(visual_office.START_TEXT["Developer_Agent"], "Scrivo il codice…")

    def test_squad_roles_in_avatar_of(self):
        """Verifica che i 4 ruoli della squad abbiano avatar"""
        squad_roles = ["Planner", "Researcher", "Skeptic", "Synthesizer"]
        for role in squad_roles:
            self.assertIn(role, visual_office.AVATAR_OF, f"Ruolo {role} mancante in AVATAR_OF")

    def test_squad_roles_in_start_text(self):
        """Verifica che i 4 ruoli della squad abbiano testo iniziale"""
        squad_roles = ["Planner", "Researcher", "Skeptic", "Synthesizer"]
        for role in squad_roles:
            self.assertIn(role, visual_office.START_TEXT, f"Ruolo {role} mancante in START_TEXT")

    def test_squad_roles_in_node_label(self):
        """Verifica che i 4 ruoli della squad abbiano etichetta"""
        squad_roles = ["Planner", "Researcher", "Skeptic", "Synthesizer"]
        for role in squad_roles:
            self.assertIn(role, visual_office.NODE_LABEL, f"Ruolo {role} mancante in NODE_LABEL")

    def test_squad_start_text_values(self):
        """Verifica i valori specifici di START_TEXT per i ruoli della squad"""
        self.assertEqual(visual_office.START_TEXT["Planner"], "Scompongo la domanda in sotto-domande…")
        self.assertEqual(visual_office.START_TEXT["Researcher"], "Rispondo alle sotto-domande con le fonti…")
        self.assertEqual(visual_office.START_TEXT["Skeptic"], "Cerco errori e affermazioni senza fonte…")
        self.assertEqual(visual_office.START_TEXT["Synthesizer"], "Scrivo la risposta finale…")

    def test_end_text_product_manager_normal_text(self):
        """Test _end_text per Product_Manager con testo normale italiano"""
        update = {"conversation": [{"agent": "Product_Manager", "content": "Aggiungere il riepilogo calorie settimanale. Criteri: 1) totale per giorno, 2) media, 3) visibile su iPhone."}]}
        text, extra = visual_office._end_text("Product_Manager", update)
        self.assertTrue(text.startswith("📋 Compito: "))
        self.assertIn("Aggiungere il riepilogo calorie", text)
        self.assertLessEqual(len(text), len("📋 Compito: ") + 110 + 1)  # +1 per eventuale ellissi
        self.assertEqual(extra["detail"], update["conversation"][0]["content"])

    def test_end_text_product_manager_json_text(self):
        """Test _end_text per Product_Manager con testo JSON"""
        json_text = '{"changes": [{"file": "a.py", "edit": "modify"}]}'
        update = {"conversation": [{"agent": "Product_Manager", "content": json_text}]}
        text, extra = visual_office._end_text("Product_Manager", update)
        self.assertEqual(text, "Il Product Manager ha preparato le correzioni da fare")
        self.assertEqual(extra["detail"], json_text)

    def test_end_text_product_manager_empty_text(self):
        """Test _end_text per Product_Manager con testo vuoto usa fallback"""
        update = {"conversation": [{"agent": "Product_Manager", "content": ""}]}
        text, extra = visual_office._end_text("Product_Manager", update)
        self.assertEqual(text, "📋 Compito: il Product Manager ha scritto il task")
        self.assertEqual(extra["detail"], "")

    def test_end_text_product_manager_english_text(self):
        """Test _end_text per Product_Manager con testo inglese usa fallback"""
        update = {"conversation": [{"agent": "Product_Manager", "content": "The user wants to add a weekly calorie summary with daily totals and average."}]}
        text, extra = visual_office._end_text("Product_Manager", update)
        self.assertEqual(text, "📋 Compito: il Product Manager ha scritto il task")
        self.assertEqual(extra["detail"], update["conversation"][0]["content"])

    def test_squad_avatar_values(self):
        """Verifica i valori specifici di AVATAR_OF per i ruoli della squad"""
        self.assertEqual(visual_office.AVATAR_OF["Planner"], "planner")
        self.assertEqual(visual_office.AVATAR_OF["Researcher"], "researcher")
        self.assertEqual(visual_office.AVATAR_OF["Skeptic"], "skeptic")
        self.assertEqual(visual_office.AVATAR_OF["Synthesizer"], "synthesizer")

    def test_squad_node_label_values(self):
        """Verifica i valori specifici di NODE_LABEL per i ruoli della squad"""
        self.assertEqual(visual_office.NODE_LABEL["Planner"], "Planner")
        self.assertEqual(visual_office.NODE_LABEL["Researcher"], "Researcher")
        self.assertEqual(visual_office.NODE_LABEL["Skeptic"], "Skeptic")
        self.assertEqual(visual_office.NODE_LABEL["Synthesizer"], "Synthesizer")

    def test_format_llm_log_success_no_fallback(self):
        """Successo senza fallback: messaggio semplice con secondi arrotondati"""
        result = visual_office.format_llm_log("gpt-4", 2.3, [], True)
        self.assertEqual(result, "🧠 Il modello gpt-4 ha risposto in 2 s")

    def test_format_llm_log_success_with_fallback(self):
        """Successo con fallback: include il numero di modelli provati prima"""
        result = visual_office.format_llm_log("gpt-4", 5.7, ["model-a", "model-b"], True)
        self.assertEqual(result, "🧠 Il modello gpt-4 ha risposto in 6 s (ha provato prima altri 2 modelli)")

    def test_format_llm_log_failure(self):
        """Fallimento totale: nessun modello ha risposto"""
        result = visual_office.format_llm_log("gpt-4", 10.0, ["model-a", "model-b", "model-c"], False)
        self.assertEqual(result, "⛔ Nessun modello ha risposto (3 tentativi)")

    def test_format_llm_log_rounding(self):
        """Verifica l'arrotondamento corretto dei secondi (round half to even di Python)"""
        self.assertEqual(visual_office.format_llm_log("m", 0.4, [], True), "🧠 Il modello m ha risposto in 0 s")
        self.assertEqual(visual_office.format_llm_log("m", 0.5, [], True), "🧠 Il modello m ha risposto in 0 s")
        self.assertEqual(visual_office.format_llm_log("m", 1.5, [], True), "🧠 Il modello m ha risposto in 2 s")
        self.assertEqual(visual_office.format_llm_log("m", 2.5, [], True), "🧠 Il modello m ha risposto in 2 s")


def read_events(runs: Path, session: str) -> list[dict]:
    path = runs / session / visual_office.EVENTS_FILE
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


class EmitterCase(unittest.TestCase):
    """Emettitore acceso che scrive in una cartella runs/ temporanea."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        patches = [mock.patch.object(visual_office, "RUNS_DIR", self.runs),
                   mock.patch.object(visual_office, "_active", True),
                   mock.patch.dict(visual_office._session, clear=True)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)


class SummarizeTest(unittest.TestCase):
    def test_json_task_reads_as_text(self):
        text = '```json\n{"id": "t1", "titolo": "Aggiungi la riga", "descrizione": "Sotto il titolo.", "azioni": ["a", "b"]}\n```'
        self.assertEqual(visual_office.summarize(text), "Aggiungi la riga. Sotto il titolo. Azioni: • a • b")
        self.assertEqual(visual_office.summarize("Testo {non json}"), "Testo {non json}")

    def test_keeps_long_text_whole(self):
        text = "parola " * 70
        self.assertEqual(visual_office.summarize(text), text.strip())

    def test_drops_search_replace_blocks(self):
        text = "Aggiungo la card.\nFILE: a.html\n<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE"
        self.assertEqual(visual_office.summarize(text), "Aggiungo la card.")

    def test_reads_feedback_from_qa_json(self):
        self.assertEqual(visual_office.summarize('{"approved": false, "feedback": "Card fuori schermo"}'),
                         "Card fuori schermo")


class TrackTest(EmitterCase):
    def test_wrapper_returns_node_update_unchanged(self):
        node = visual_office.track("QA_Agent", lambda state: {"approved": True, "conversation": []})
        self.assertEqual(node({"session": "s", "cycle": 1}), {"approved": True, "conversation": []})
        self.assertEqual([e["phase"] for e in read_events(self.runs, "s")], ["start", "end"])

    def test_track_reads_project_from_house_nodes(self):
        nodes = type("Nodes", (), {"config": {"project": {"name": "Dieta"}}, "qa": lambda self, state: {}})()
        visual_office.track("QA_Agent", nodes.qa)({"session": "s"})
        self.assertEqual([e["project"] for e in read_events(self.runs, "s")], ["Dieta", "Dieta"])

    def test_events_inside_a_node_inherit_session_and_node(self):
        """Il bug di prima: i passi del QA sul simulatore finivano in 'senza-sessione'."""
        def qa(state):
            visual_office.emit(None, "tool", "📱 tap (1, 2)", tool="mobile_action")
            visual_office.llm_call(model="m", provider="p", seconds=1.0, prompt_tokens=10, completion_tokens=2)
            return {"approved": False, "conversation": [{"agent": "QA_Agent", "content": "no"}]}

        visual_office.begin_session("Dieta", "S-1", "task")
        visual_office.track("QA_Agent", qa)({"session": "S-1", "cycle": 2, "task": "task"})
        events = read_events(self.runs, "S-1")
        self.assertEqual([e["phase"] for e in events], ["session_start", "start", "tool", "llm", "end"])
        for event in events[1:]:
            self.assertEqual((event["session"], event["project"], event["cycle"]), ("S-1", "Dieta", 2))
        self.assertEqual(events[2]["node"], "QA_Agent")
        self.assertEqual(events[3]["avatar"], "qa")
        self.assertEqual(events[2]["tool"], "mobile_action")

    def test_track_task_long_uses_frase_italiana(self):
        """Un task lungo ma sotto TASK_LIMIT resta intero; oltre il limite viene tagliato in modo pulito."""
        long_task = (
            "Questo è un ordine molto lungo che supera abbondantemente i centosessanta caratteri "
            "per verificare che la funzione frase_italiana lo tagli in modo pulito alla fine di una frase "
            "e non a metà parola come faceva summarize prima di questa correzione."
        )
        self.assertGreater(len(long_task), 160)

        def dummy_node(state):
            return {}

        wrapped = visual_office.track("Product_Manager", dummy_node)
        result = wrapped({"session": "test-session", "cycle": 1, "task": long_task})

        events = read_events(self.runs, "test-session")
        # Trova l'evento di start del nodo
        start_event = next(e for e in events if e.get("phase") == "start" and e.get("node") == "Product_Manager")
        task_value = start_event.get("task", "")

        # Un task sotto TASK_LIMIT non viene più tagliato (prima finiva a 160 caratteri)
        self.assertTrue(task_value.startswith("Questo è un ordine molto lungo"))
        self.assertIn("prima di questa correzione", task_value)
        self.assertLessEqual(len(task_value), visual_office.TASK_LIMIT + 1)
        self.assertFalse((self.runs / "senza-sessione").exists())

    def test_error_is_recorded_and_raised(self):
        def broken(state):
            raise RuntimeError("git rotto")
        with self.assertRaises(RuntimeError):
            visual_office.track("Developer_Agent", broken)({"session": "s"})
        self.assertIn("git rotto", read_events(self.runs, "s")[-1]["text"])

    def test_route_and_session_end(self):
        visual_office.begin_session("P", "s")
        target = visual_office.route("QA_Agent", "Product_Manager", {"cycle": 1, "approved": False}, 3)
        visual_office.end_session({"approved": False, "cycle": 3}, interrupted="quota finita")
        self.assertEqual(target, "Product_Manager")
        route, end = read_events(self.runs, "s")[1:]
        self.assertEqual((route["next"], route["reason"]), ("Product_Manager", "respinto dal QA, si riparte dal PM"))
        self.assertEqual(end["outcome"], "interrupted")

    def test_route_controlli_falliti_formats_chronicle(self):
        """Verifica la formattazione della cronaca per controlli falliti."""
        visual_office.begin_session("P", "s")
        target = visual_office.route(
            "Controlli_Automatici", "Developer_Agent",
            {"cycle": 3}, max_cycles=6
        )
        self.assertEqual(target, "Developer_Agent")
        route = read_events(self.runs, "s")[1]
        self.assertEqual(route["next"], "Developer_Agent")
        self.assertEqual(route["reason"], "controlli falliti, si corregge")
        self.assertIn(
            "Passa al Developer: i controlli sono falliti e il Developer deve correggere. Tentativo 3 di 6.",
            route["text"]
        )

    def test_route_respinto_da_qa_formats_chronicle(self):
        """Verifica la formattazione della cronaca per lavoro respinto dal QA."""
        visual_office.begin_session("P", "s")
        target = visual_office.route(
            "QA_Agent", "Product_Manager",
            {"cycle": 7, "approved": False}, max_cycles=6
        )
        self.assertEqual(target, "Product_Manager")
        route = read_events(self.runs, "s")[1]
        self.assertEqual(route["next"], "Product_Manager")
        self.assertEqual(route["reason"], "respinto dal QA, si riparte dal PM")
        self.assertIn(
            "Passa al Product Manager: il QA ha respinto il lavoro e si riparte dal Product Manager. Tentativo 6 di 6.",
            route["text"]
        )

    def test_developer_end_carries_diff(self):
        with tempfile.TemporaryDirectory() as repo:
            def git(*args):
                return visual_office._git(repo, "-c", "user.email=a@b", "-c", "user.name=a", *args)
            # Il deposito finto nasce con git e basta. `_git` prima di partire chiede le impostazioni del progetto, che qui
            # ancora non c'è: git le cerca nelle cartelle sopra, e nel recinto lì trova un «.git» messo apposta che lo ferma.
            subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True, timeout=60)
            git("commit", "-q", "--allow-empty", "-m", "base")
            base = git("rev-parse", "HEAD").strip()
            Path(repo, "a.txt").write_text("uno\ndue\n")
            git("add", "a.txt")
            git("commit", "-q", "-m", "dev")
            head = git("rev-parse", "HEAD").strip()

            def dev(state):
                return {"head_sha": head, "conversation": [{"agent": "Developer_Agent", "content": "fatto"}]}
            visual_office.track("Developer_Agent", dev)({"session": "s", "worktree": repo, "head_sha": base})
        end = read_events(self.runs, "s")[-1]
        self.assertEqual(end["files"], [{"path": "a.txt", "added": "2", "removed": "0"}])
        self.assertIn("+uno", end["diff"])

    def test_inactive_emitter_writes_nothing(self):
        with mock.patch.object(visual_office, "_active", False):
            visual_office.emit("QA_Agent", "say", "ciao", session="s")
        self.assertEqual(read_events(self.runs, "s"), [])


class OfficeSessionsTest(unittest.TestCase):
    def write(self, runs: Path, session: str, *events: dict):
        for event in events:
            visual_office.append_event(runs, {"session": session, "ts": time.time(), **event})

    def test_replays_history_and_summarizes_every_session(self):
        with tempfile.TemporaryDirectory() as runs:
            runs = Path(runs)
            self.write(runs, "A", {"phase": "session_start", "project": "P"},
                       {"phase": "llm", "model": "m1", "prompt_tokens": 100, "completion_tokens": 20,
                        "fallbacks": ["x: 429"]},
                       {"phase": "session_end", "outcome": "approved", "approved": True, "pr_url": "https://pr"})
            self.write(runs, "B", {"phase": "session_start", "project": "P"},
                       {"phase": "start", "node": "Developer_Agent", "avatar": "dev", "text": "scrivo"})
            office = visual_office.Office(runs)
            office.scan()
            by_name = {s["session"]: s for s in office.summaries()}
            self.assertEqual(by_name["A"]["status"], "approvata")
            self.assertEqual((by_name["A"]["prompt_tokens"], by_name["A"]["fallbacks"]), (100, 1))
            self.assertEqual(by_name["A"]["pr_url"], "https://pr")
            self.assertEqual(by_name["B"]["status"], "in corso")
            self.assertEqual(office.summaries()[0]["session"], "B")   # le attive vengono prima
            self.assertEqual(office.snapshot()["session"]["session"], "B")
            # Righe nuove si leggono senza rileggere le vecchie; una riga a metà aspetta.
            self.write(runs, "B", {"phase": "end", "node": "Developer_Agent", "avatar": "dev"})
            with open(runs / "B" / visual_office.EVENTS_FILE, "a") as handle:
                handle.write('{"phase": "sta')
            self.assertEqual(office.scan(), 1)
            self.assertEqual(len(office.session_events("B")), 3)

    def test_filters_project_and_flags_stalled_sessions(self):
        with tempfile.TemporaryDirectory() as runs:
            runs = Path(runs)
            self.write(runs, "prova-1", {"phase": "start", "project": "prova"})
            self.write(runs, "P-1", {"phase": "start", "project": "Pianificatore", "ts": time.time() - 3600})
            office = visual_office.Office(runs, project="pianificatore")
            office.scan()
            self.assertEqual([(s["session"], s["status"]) for s in office.summaries()], [("P-1", "ferma?")])

    def test_old_silent_sessions_are_closed_and_not_followed(self):
        with tempfile.TemporaryDirectory() as runs:
            runs = Path(runs)
            self.write(runs, "morta", {"phase": "start", "ts": time.time() - 3 * 3600})
            self.write(runs, "finita", {"phase": "session_start"}, {"phase": "session_end", "outcome": "approved"})
            office = visual_office.Office(runs)
            office.scan()
            by_name = {s["session"]: s["status"] for s in office.summaries()}
            self.assertEqual(by_name, {"morta": "interrotta?", "finita": "approvata"})
            # In automatico si segue solo una sessione aperta: qui nessuna.
            self.assertEqual(office.snapshot()["session"], {})
            self.assertEqual(office.snapshot("finita")["session"]["session"], "finita")  # scelta a mano
            self.write(runs, "viva", {"phase": "start"})
            office.scan()
            self.assertEqual(office.snapshot()["session"]["session"], "viva")

    def test_session_status_follows_its_process(self):
        import os, subprocess
        gone = subprocess.Popen(["true"])
        gone.wait()
        with tempfile.TemporaryDirectory() as runs:
            runs = Path(runs)
            hour_ago = time.time() - 3600
            self.write(runs, "viva", {"phase": "session_start", "pid": os.getpid(), "ts": hour_ago - 60},
                       {"phase": "start", "ts": hour_ago - 3 * 3600 + 3540})
            self.write(runs, "morta", {"phase": "session_start", "pid": gone.pid}, {"phase": "start"})
            office = visual_office.Office(runs)
            with mock.patch.object(visual_office, "process_alive", lambda pid, since: pid == os.getpid()):
                office.scan()
                by_name = {s["session"]: s["status"] for s in office.summaries()}
            # Viva ma muta da ore: resta "ferma?", mai "interrotta?". Processo chiuso: interrotta subito.
            self.assertEqual(by_name, {"viva": "ferma?", "morta": "interrotta"})
            self.assertEqual(office.snapshot()["session"]["session"], "viva")

    @serve_fuori_dal_recinto("ps")
    def test_process_alive_rejects_reused_pid(self):
        import os
        self.assertTrue(visual_office.process_alive(os.getpid(), time.time()))
        self.assertFalse(visual_office.process_alive(os.getpid(), 1.0))   # avviato dopo la sessione
        self.assertEqual(visual_office._elapsed("1-02:03:04"), 93784)

    def test_light_events_hide_heavy_fields(self):
        event = visual_office.light({"id": 1, "text": "x", "diff": "+a", "detail": "lungo"})
        self.assertEqual(event, {"id": 1, "text": "x", "more": True})
        old = visual_office.light({"phase": "end", "text": "Task: aggiungi…", "detail": "Task: aggiungi la riga intera"})
        self.assertEqual(old["text"], "Task: aggiungi la riga intera")
        moved = visual_office.light({"node": "Controlli_Automatici", "avatar": "qa", "text": "test"})
        self.assertEqual(moved["avatar"], "test")   # gli eventi vecchi passano all'omino Test
        raw = visual_office.light({"phase": "end", "text": '{ "titolo": "Riga" }', "detail": '{"titolo": "Riga"}'})
        self.assertEqual(raw["text"], "Riga.")


class ServerTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.runs_dir = Path(tempfile.mkdtemp())
        # Crea una cartella e un file "evil" fuori dalle cartelle ammesse
        self.evil_dir = self.runs_dir / "evil"
        self.evil_dir.mkdir()
        self.evil_file = self.evil_dir / "test.txt"
        self.evil_file.write_text(" contenuto malevolo ")


    def test_outside_paths_return_404(self):
        """Verifica che i percorsi fuori dalle cartelle ammesse restituiscano 404"""
        import threading
        from http.server import ThreadingHTTPServer
        import urllib.request

        # Avvia il server
        office = visual_office.Office(self.runs_dir)
        office.scan()
        server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, visual_office.TEMPLATES))
        server.office = office
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        
        try:
            # Richiesta al file Evil
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/prompt?name={self.evil_file.name}")
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(cm.exception.code, 404)
        finally:
            server.shutdown()
            thread.join(timeout=2)

    def test_security_headers_present(self):
        """Verifica che le risposte HTTP includano header di sicurezza."""
        import threading
        from http.server import ThreadingHTTPServer
        import urllib.request

        office = visual_office.Office(self.runs_dir)
        office.scan()
        server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, visual_office.TEMPLATES))
        server.office = office
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # Richiesta alla root per verificare gli header
            req = urllib.request.Request(f"http://127.0.0.1:{port}/")
            with urllib.request.urlopen(req, timeout=5) as resp:
                headers = resp.headers
                # X-Content-Type-Options deve essere presente
                self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
                # Content-Security-Policy deve essere presente
                csp = headers.get("Content-Security-Policy")
                self.assertIsNotNone(csp)
                self.assertIn("default-src 'self'", csp)
                self.assertIn("img-src 'self' data:", csp)
                self.assertIn("style-src 'self' 'unsafe-inline'", csp)
                self.assertIn("script-src 'self'", csp)
                self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)  # B89: niente codice scritto dentro la pagina
        finally:
            server.shutdown()
            thread.join(timeout=2)

    def test_event_round_trip_detail_sse_and_screenshot(self):
        with tempfile.TemporaryDirectory() as runs:
            shot = Path(runs) / "sessione" / "screens" / "screen-1.png"
            shot.parent.mkdir(parents=True)
            shot.write_bytes(b"\x89PNG fake")
            server = visual_office.serve(port=0, runs_dir=Path(runs), watch=False)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_address[1]}"

            def post(event):
                return urllib.request.urlopen(urllib.request.Request(
                    f"{base}/api/event", data=json.dumps(event).encode(), method="POST",
                    headers={"Content-Type": "application/json", "X-Ufficio": "1"}), timeout=5)
            try:
                post({"node": "Developer_Agent", "phase": "start", "text": "Scrivo il codice",
                      "session": "sessione", "detail": "testo lungo"}).close()
                with self.assertRaises(urllib.error.HTTPError) as refused:
                    post({"node": "QA_Agent", "phase": "say", "text": "senza sessione"})
                refused.exception.close()
                self.assertTrue((Path(runs) / "sessione" / visual_office.EVENTS_FILE).exists())
                server.office.shots_checked = 0
                server.office.refresh_shots()
                state = json.load(urllib.request.urlopen(f"{base}/api/state", timeout=5))
                self.assertEqual(state["avatars"]["dev"]["text"], "Scrivo il codice")
                self.assertNotIn("detail", state["events"][0])
                self.assertEqual(state["session"]["session"], "sessione")
                self.assertEqual(state["screenshot"]["name"], "screen-1.png")
                event_id = state["events"][0]["id"]
                full = json.load(urllib.request.urlopen(f"{base}/api/event?id={event_id}", timeout=5))
                self.assertEqual(full["detail"], "testo lungo")
                self.assertEqual(len(json.load(urllib.request.urlopen(f"{base}/api/sessions", timeout=5))), 1)
                png = urllib.request.urlopen(f"{base}/api/screenshot/latest?session=sessione", timeout=5).read()
                self.assertEqual(png, b"\x89PNG fake")
                page = urllib.request.urlopen(f"{base}/", timeout=5).read().decode()
                self.assertIn("Sala controllo", page)
                # La diretta riparte da Last-Event-ID: niente si perde tra una riconnessione e l'altra.
                request = urllib.request.Request(f"{base}/api/events", headers={"Last-Event-ID": "0"})
                with urllib.request.urlopen(request, timeout=5) as stream:
                    head = stream.read1(4096).decode()
                    self.assertIn("event: hello", head)   # versione della pagina: se cambia, si ricarica
                    while "event: all_sessions" not in head:
                        head += stream.read1(4096).decode()
                self.assertIn("event: agent", head)
                self.assertIn("Scrivo il codice", head)
                self.assertIn("event: all_sessions", head)
                # Dopo un riavvio dell'ufficio la pagina ha un id più alto di quelli nuovi: ricarica.
                request = urllib.request.Request(f"{base}/api/events", headers={"Last-Event-ID": "999"})
                with urllib.request.urlopen(request, timeout=5) as stream:
                    self.assertIn("event: reset", stream.read1(4096).decode())
                # Lo screenshot senza griglia, se c'è, è quello che si mostra.
                clean = shot.parent / "pulito" / shot.name
                clean.parent.mkdir()
                clean.write_bytes(b"\x89PNG pulito")
                png = urllib.request.urlopen(f"{base}/api/screenshot/latest?session=sessione", timeout=5).read()
                self.assertEqual(png, b"\x89PNG pulito")
            finally:
                server.shutdown()
                server.server_close()


class PromptAndNotifyTest(EmitterCase):
    def test_llm_call_saves_prompt_without_images(self):
        visual_office.begin_session("P", "s")
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
        visual_office.llm_call(model="m", messages=[{"role": "user", "content": [{"type": "text", "text": "guarda"}, image]}],
                               response="vedo un pulsante")
        event = read_events(self.runs, "s")[-1]
        record = json.loads((self.runs / "s" / event["prompt"]).read_text())
        self.assertEqual(record["response"], "vedo un pulsante")
        self.assertNotIn("base64", json.dumps(record))

    def test_notifies_only_live_endings_and_stalls_once(self):
        sent = []
        visual_office.append_event(self.runs, {"session": "old", "phase": "session_end", "ts": 1, "text": "vecchia"})
        visual_office.append_event(self.runs, {"session": "slow", "phase": "start", "ts": time.time() - 3600})
        office = visual_office.Office(self.runs, notify=lambda title, text: sent.append(text))
        office.scan()
        office.live = True
        visual_office.append_event(self.runs, {"session": "new", "phase": "session_end", "ts": time.time(),
                                               "text": "✅ Approvata"})
        office.scan()
        office.scan()
        self.assertEqual(sent, ["✅ Approvata"])   # lo storico e la sessione già ferma non avvisano
        visual_office.append_event(self.runs, {"session": "new2", "phase": "start", "ts": time.time() - 3600})
        office.scan()
        office.scan()
        self.assertEqual(len(sent), 2)
        self.assertIn("new2", sent[1])

    def test_full_event_is_read_back_from_file(self):
        visual_office.append_event(self.runs, {"session": "s", "phase": "end", "text": "x", "diff": "+riga"})
        office = visual_office.Office(self.runs)
        office.scan()
        self.assertNotIn("diff", office.recent[0])
        self.assertEqual(office.full_event(office.recent[0]["id"])["diff"], "+riga")
        self.assertEqual(office.full_event(office.recent[0]["id"], "s")["diff"], "+riga")
        self.assertIsNone(office.full_event(999))

    def test_deleted_session_disappears(self):
        import shutil
        for name in ("tieni", "cancella"):
            visual_office.append_event(self.runs, {"session": name, "phase": "start"})
        office = visual_office.Office(self.runs)
        office.scan()
        shutil.rmtree(self.runs / "cancella")
        office.scan()
        self.assertEqual([s["session"] for s in office.summaries()], ["tieni"])
        self.assertEqual({e["session"] for e in office.since(0, 0)}, {"tieni"})

    def test_since_risponde_niente_quando_l_attesa_scade(self):
        office = visual_office.Office(self.runs)
        self.assertEqual(office.since(0, 0), [])  # nessun evento
        visual_office.append_event(self.runs, {"session": "s", "phase": "start"})
        office.scan()
        ultimo = office.since(0, 0)[-1]["id"]
        self.assertEqual(office.since(ultimo, 0), [])  # già visti tutti

    def test_old_sessions_stay_as_summaries_and_reload_from_file(self):
        for n in range(visual_office.KEEP_CLOSED + 3):
            visual_office.append_event(self.runs, {"session": f"s{n}", "phase": "session_start"})
            visual_office.append_event(self.runs, {"session": f"s{n}", "phase": "end", "text": f"fatto {n}",
                                                   "detail": "lungo"})
            visual_office.append_event(self.runs, {"session": f"s{n}", "phase": "session_end", "outcome": "approved"})
        office = visual_office.Office(self.runs)
        office.scan()
        self.assertEqual(office.loaded, {})          # all'avvio solo i riassunti
        self.assertEqual(len(office.summaries()), visual_office.KEEP_CLOSED + 3)
        first = office.session_events("s0")
        self.assertEqual([e["phase"] for e in first], ["session_start", "end", "session_end"])
        self.assertNotIn("detail", first[1])
        self.assertEqual(office.full_event(first[1]["id"], "s0")["detail"], "lungo")
        for n in range(1, visual_office.KEEP_CLOSED + 3):
            office.snapshot(f"s{n}")
        self.assertEqual(len(office.loaded), visual_office.KEEP_CLOSED)
        self.assertNotIn("s0", office.loaded)        # la meno recente torna solo riassunto
        self.assertEqual(office.session_events("s0"), first)   # e si rilegge uguale, stessi id
        self.assertEqual(office.session_events("nessuna"), [])


class SquadDemoTest(EmitterCase):
    """Test che run_demo emetta gli eventi start/end per i 4 ruoli della squad."""

    def test_run_demo_emits_squad_events(self):
        """Esegue run_demo con pausa minima e verifica la presenza degli 8 eventi squad."""
        # Mock time.sleep per evitare attese reali
        with mock.patch("time.sleep") as mock_sleep:
            visual_office.run_demo(pause=0.01)

        # Legge gli eventi scritti dalla demo
        events = read_events(self.runs, visual_office._session["session"])

        # Filtra solo gli eventi dei 4 ruoli squad con phase start/end
        squad_roles = ("Planner", "Researcher", "Skeptic", "Synthesizer")
        squad_events = [
            (e["node"], e["phase"])
            for e in events
            if e["node"] in squad_roles and e["phase"] in ("start", "end")
        ]

        # Verifica che per ogni ruolo ci sia start e end (8 eventi totali)
        expected = [
            ("Planner", "start"), ("Planner", "end"),
            ("Researcher", "start"), ("Researcher", "end"),
            ("Skeptic", "start"), ("Skeptic", "end"),
            ("Synthesizer", "start"), ("Synthesizer", "end"),
        ]
        self.assertEqual(squad_events, expected)


if __name__ == "__main__":
    unittest.main()


class OrdersTest(unittest.TestCase):
    def _office(self, events, status_pid=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = Path(tmp.name)
        (runs / "s1").mkdir()
        (runs / "s1" / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        office = visual_office.Office(runs)
        office.scan()
        return office

    def test_each_session_start_is_an_order_with_its_outcome(self):
        now = time.time()
        office = self._office([
            {"phase": "session_start", "task": "uno", "ts": now - 50},
            {"phase": "session_end", "outcome": "approved", "ts": now - 40},
            {"phase": "session_start", "task": "due", "ts": now - 30},
            {"phase": "session_end", "outcome": "rejected", "ts": now - 20},
            {"phase": "session_start", "task": "tre", "ts": now - 10},
        ])
        orders = office.orders("s1")
        self.assertEqual([o["task"] for o in orders], ["uno", "due", "tre"])
        self.assertEqual([o["state"] for o in orders], ["ok", "ko", "wip"])

    def test_long_order_and_step_texts_are_not_cut(self):
        long_task = "Ordine lungo. " + "Il cliente vuole una pagina completa. " * 30
        office = self._office([
            {"phase": "session_start", "task": long_task, "ts": time.time() - 20},
            {"node": "Product_Manager", "phase": "end", "text": long_task, "cycle": 1, "ts": time.time() - 10},
            {"node": "QA_Agent", "phase": "end", "text": "Respinto: " + "motivo " * 120, "approved": False,
             "cycle": 1, "ts": time.time() - 5},
        ])
        order = office.orders("s1")[0]
        self.assertEqual(order["task"], long_task)
        self.assertEqual(order["steps"][0]["text"], long_task.strip())
        self.assertTrue(order["steps"][0]["verdict"].strip().endswith("motivo"))

    def test_session_title_keeps_a_long_order(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(visual_office, "RUNS_DIR", Path(tmp)), \
                mock.patch.object(visual_office, "_active", True):
            task = "Costruisci la pagina. " + "Dettaglio importante. " * 15
            visual_office.begin_session("p", "s9", task)
            self.assertEqual(visual_office._session["task"], task.strip())

    def test_checks_text_is_plain_italian(self):
        ok = visual_office.checks_text({
            "checks_failed": False,
            "test_report": {"passed": True, "output": "===== 58 passed in 1.3s ====="},
            "sonar_report": {"passed": True, "quality_gate": "OK"}})
        self.assertEqual(ok, "✅ Controlli superati: test superati (58 superati); SonarCloud ha approvato il codice nuovo.")
        ko = visual_office.checks_text({
            "checks_failed": True,
            "test_report": {"passed": False, "exit_code": 1, "output": "2 failed, 56 passed in 2s",
                            "failures": "FAILED tests/test_a.py::test_uno - boom\nFAILED tests/test_a.py::test_due"},
            "sonar_report": {"passed": False, "quality_gate": "ERROR", "bugs": 2,
                             "failed_conditions": [{"metric": "new_coverage", "actual": "40", "comparator": "LT",
                                                    "threshold": "80"}]}})
        self.assertTrue(ko.startswith("❌ Controlli falliti: test falliti (2 falliti, 56 superati): tests/test_a.py::test_uno"))
        self.assertIn("new_coverage è 40 (soglia LT 80)", ko)
        self.assertIn("2 bug nel codice nuovo", ko)
        self.assertNotIn("exit", ko)
        info = visual_office.checks_text({
            "checks_failed": False, "test_report": {"passed": True, "output": "Ran 40 tests OK"},
            "sonar_report": {"passed": True, "informational": True, "branch": "main", "quality_gate": "ERROR",
                             "bugs": 1, "vulnerabilities": 6}})
        self.assertEqual(info, "✅ Controlli superati: test superati; SonarCloud non ha analizzato le modifiche di "
                               "questa sessione (nessuna PR): il report del ramo main è solo informativo "
                               "(Quality Gate ERROR, 1 bug, 6 vulnerabilità già presenti).")
        early = visual_office.checks_text({"checks_failed": True, "feedback": "Nessuna modifica al codice: implementa il task."})
        self.assertEqual(early, "❌ Controlli falliti: Nessuna modifica al codice: implementa il task.")

    def test_checks_outcome_appears_in_the_order_step(self):
        now = time.time()
        office = self._office([
            {"phase": "session_start", "task": "ordine", "ts": now - 30},
            {"node": "Product_Manager", "phase": "end", "text": "Compito", "cycle": 1, "ts": now - 20},
            {"node": "Controlli_Automatici", "phase": "end", "text": "❌ Controlli falliti: test falliti (2 falliti).",
             "cycle": 1, "ts": now - 10},
        ])
        self.assertEqual(office.orders("s1")[0]["steps"][0]["checks"], "❌ Controlli falliti: test falliti (2 falliti).")

    def test_step_title_is_the_goal_not_a_cut(self):
        body = ("1. Obiettivo: Sostituire la riga esatta del prompt QA in orchestrator.py con la nuova versione "
                "che specifica formato feedback approvato/respinto. File: orchestrator.py - La riga originale "
                "viene sostituita esattamente come specificato nel blocco SEARCH - I test esistenti passano")
        self.assertEqual(visual_office.step_title(body),
                         "Sostituire la riga esatta del prompt QA in orchestrator.py con la nuova versione "
                         "che specifica formato feedback approvato/respinto")
        self.assertEqual(visual_office.step_title("Task - Step 1/3: base"), "Task - Step 1/3: base")

    def test_summaries_never_cut_mid_word_or_mid_sentence(self):
        text = "Prima frase completa e chiara. " + "Seconda frase abbastanza lunga da non entrare tutta nel limite. " * 3
        out = visual_office.summarize(text, 70)
        self.assertEqual(out, "Prima frase completa e chiara.")
        one = visual_office.summarize("parola " * 40, 50)
        self.assertTrue(one.endswith("parola…"))

    def test_order_has_a_one_sentence_title(self):
        task = "Una sola modifica in tools/x.py (riga 364 circa). Poi sistema anche i test di tutto il resto."
        office = self._office([{"phase": "session_start", "task": task, "ts": time.time()}])
        self.assertEqual(office.orders("s1")[0]["title"], "Una sola modifica in tools/x.py (riga 364 circa)")

    def test_product_manager_bubble_says_what_to_do(self):
        update = {"conversation": [{"agent": "Product_Manager", "content":
                  "Obiettivo: Aggiungere il bottone Esporta alla pagina. File: app.js - Collega il click al download"}]}
        text, extra = visual_office._end_text("Product_Manager", update)
        self.assertEqual(text, "📋 Compito: Aggiungere il bottone Esporta alla pagina")
        self.assertIn("Collega il click", extra["detail"])

    def test_unknown_session_has_no_orders(self):
        self.assertEqual(self._office([]).orders("nessuna"), [])

    def test_campaign_orders_follow_their_sessions(self):
        now = time.time()
        office = self._office([
            {"phase": "session_start", "task": "Solo in a_b.py fai uno", "ts": now - 50},
            {"phase": "session_end", "outcome": "approved", "ts": now - 40},
        ])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        camp = office.runs_dir / "ordini"
        camp.mkdir()
        (camp / "1.txt").write_text("Solo in a_b.py fai uno")
        (camp / "2.txt").write_text("Altro ordine mai partito")
        (camp / "coda-in-pausa.txt").write_text("2")
        orders = office.campaigns()[0]["orders"]
        self.assertEqual([(o["name"], o["state"]) for o in orders], [("1", "ok"), ("2", "wip")])
        self.assertEqual(orders[1]["label"], "in coda")

    def test_steps_follow_product_manager_tasks_and_qa_verdicts(self):
        now = time.time()
        office = self._office([
            {"phase": "session_start", "task": "ordine", "ts": now - 90},
            {"node": "Product_Manager", "phase": "end", "text": "Primo compito", "cycle": 1, "ts": now - 80},
            {"node": "Developer_Agent", "phase": "start", "cycle": 1, "ts": now - 70},
            {"node": "QA_Agent", "phase": "end", "text": "Respinto: manca", "approved": False, "cycle": 1, "ts": now - 60},
            {"node": "Product_Manager", "phase": "end", "text": "Secondo compito", "cycle": 2, "ts": now - 50},
            {"node": "QA_Agent", "phase": "end", "text": "Ok", "approved": True, "cycle": 2, "ts": now - 40},
            {"node": "Product_Manager", "phase": "end", "text": "Terzo compito", "cycle": 3, "ts": now - 30},
        ])
        steps = office.orders("s1")[0]["steps"]
        self.assertEqual([s["state"] for s in steps], ["ko", "ok", "wip"])
        self.assertEqual(steps[0]["tries"], 1)
        self.assertIn("manca", steps[0]["verdict"])

    def test_qa_approved(self):
        """Verifica la cronaca per QA approvato."""
        update = {"approved": True, "conversation": [{"content": "ok"}]}
        result, extra = visual_office._end_text("QA_Agent", update)
        self.assertEqual(result, "✅ Il QA ha approvato il lavoro")
        self.assertEqual(extra["approved"], True)
        self.assertEqual(extra["detail"], "ok")

    def test_qa_rejected_with_issues(self):
        """Verifica la cronaca per QA respinto con problemi strutturati."""
        update = {
            "approved": False,
            "conversation": [{"content": "Qualche feedback"}],
            "issues": [{"problema": "Mancano i test unitari per la nuova funzione"}]
        }
        result, extra = visual_office._end_text("QA_Agent", update)
        self.assertIn("❌ Il QA ha respinto il lavoro", result)
        self.assertIn("Mancano i test unitari per la nuova funzione", result)
        self.assertEqual(extra["approved"], False)
        self.assertEqual(extra["detail"], "Qualche feedback")
        # Verifica che il problema sia troncato a 100 caratteri se più lungo
        long_issue = "a" * 150
        update_long = {
            "approved": False,
            "conversation": [{"content": "feedback"}],
            "issues": [{"problema": long_issue}]
        }
        result_long, extra_long = visual_office._end_text("QA_Agent", update_long)
        self.assertEqual(len(result_long.split(": ")[1]), 100)
        self.assertEqual(extra_long["approved"], False)
        self.assertEqual(extra_long["detail"], "feedback")

    def test_qa_rejected_praise_then_tuttavia(self):
        """Verifica che per un parere respinto con lodi poi 'Tuttavia' si mostri la parte dopo 'Tuttavia'."""
        update = {
            "approved": False,
            "conversation": [{"content": "La modifica è corretta. Tuttavia mancano i test di integrazione"}]
        }
        result, extra = visual_office._end_text("QA_Agent", update)
        self.assertIn("❌ Il QA ha respinto il lavoro", result)
        self.assertIn("Tuttavia mancano i test di integrazione", result)
        self.assertNotIn("La modifica è corretta", result)
        self.assertEqual(extra["approved"], False)
        self.assertEqual(extra["detail"], "La modifica è corretta. Tuttavia mancano i test di integrazione")

    def test_log_text_is_downloadable_in_both_formats(self):
        office = self._office([{"phase": "say", "text": "ciao", "ts": time.time()}])
        self.assertIn('"ciao"', office.log_text("s1"))
        self.assertIn("ciao", office.log_text("s1", "txt"))
        self.assertIsNone(office.log_text("nessuna"))

    def test_planned_steps_are_waiting(self):
        now = time.time()
        office = self._office([
            {"phase": "session_start", "task": "ordine", "ts": now - 20},
            {"node": "Product_Manager", "phase": "end", "text": "Task - Step 1/3: base", "cycle": 1, "ts": now - 10},
        ])
        states = [s["state"] for s in office.orders("s1")[0]["steps"]]
        self.assertEqual(states, ["wip", "wait", "wait"])


class TestSessionFiles(unittest.TestCase):
    """Tab File: elenco e download dei file di una sessione, solo da runs/<sessione>/."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name) / "runs"
        self.session = self.runs / "s1"
        (self.session / "ricerca").mkdir(parents=True)
        (self.session / "worktree").mkdir()
        (self.session / "events.jsonl").write_text("{}\n")
        (self.session / "rapporto.md").write_text("# Rapporto\n")
        (self.session / "ricerca" / "piano.json").write_text("{}")
        (self.session / "worktree" / "pagina.html").write_text("<script>alert(1)</script>")
        (self.session / "worktree" / "codice.py").write_text("x")
        (self.session / "worktree" / "assets").mkdir()
        (self.session / "worktree" / "assets" / "hero.jpg").write_bytes(b"\xff\xd8\xff")
        (self.session / "worktree" / "index.html").write_text("<h1>Ciao</h1>")
        (self.session / "worktree" / "node_modules").mkdir()
        (self.session / "worktree" / "node_modules" / "x.js").write_text("x")
        (self.session / "worktree" / ".git").write_text("gitdir: x")
        (self.runs / "segreto.txt").write_text("fuori")
        office = visual_office.Office(self.runs)
        self.server = visual_office.OfficeServer(("127.0.0.1", 0), visual_office.make_handler(office, visual_office.TEMPLATES))
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close()))

    def get(self, path):
        return urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5)

    def test_list_skips_internal_files(self):
        names = {f["path"] for f in visual_office.session_files(self.runs, "s1")}
        self.assertEqual(names, {"rapporto.md", "worktree/pagina.html", "worktree/assets/hero.jpg", "worktree/index.html"})

    def test_empty_when_no_files_or_bad_session(self):
        (self.runs / "vuota").mkdir()
        self.assertEqual(visual_office.session_files(self.runs, "vuota"), [])
        self.assertEqual(visual_office.session_files(self.runs, "../x"), [])

    def test_text_preview_and_download(self):
        with self.get("/api/file?session=s1&path=rapporto.md") as resp:
            self.assertTrue(resp.headers["Content-Type"].startswith("text/plain"))
            self.assertNotIn("Content-Disposition", resp.headers)
            self.assertEqual(resp.read(), b"# Rapporto\n")
        with self.get("/api/file?session=s1&path=rapporto.md&download=1") as resp:
            self.assertIn("attachment", resp.headers["Content-Disposition"])

    def test_html_is_never_rendered_as_page(self):
        with self.get("/api/file?session=s1&path=worktree/pagina.html") as resp:
            self.assertTrue(resp.headers["Content-Type"].startswith("text/plain"))
            self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")
        with self.get("/api/file?session=s1&path=worktree/pagina.html&download=1") as resp:
            self.assertEqual(resp.headers["Content-Type"], "application/octet-stream")
            self.assertIn("attachment", resp.headers["Content-Disposition"])

    def test_path_traversal_and_internal_dirs_are_404(self):
        for rel in ("../segreto.txt", "..%2Fsegreto.txt", "/etc/passwd", "worktree/.git", "worktree/node_modules/x.js", "worktree/../../segreto.txt",
                    "events.jsonl", "ricerca", "nonc'e.md"):
            with self.assertRaises(urllib.error.HTTPError, msg=rel) as cm:
                self.get(f"/api/file?session=s1&path={rel}")
            self.assertEqual(cm.exception.code, 404, rel)
        with self.assertRaises(urllib.error.HTTPError):
            self.get("/api/file?session=..&path=segreto.txt")

    def test_project_files_preview_and_download(self):
        with self.get("/api/file?session=s1&path=worktree/assets/hero.jpg") as resp:
            self.assertEqual(resp.headers["Content-Type"], "image/jpeg")
        with self.get("/api/file?session=s1&path=worktree/index.html") as resp:
            self.assertTrue(resp.headers["Content-Type"].startswith("text/plain"))
            self.assertEqual(resp.read(), b"<h1>Ciao</h1>")
        areas = {f["path"]: f["area"] for f in visual_office.session_files(self.runs, "s1")}
        self.assertEqual(areas["worktree/index.html"], "progetto")
        self.assertEqual(areas["rapporto.md"], "sessione")

    def test_symlink_out_of_session_is_refused(self):
        (self.session / "link.txt").symlink_to(self.runs / "segreto.txt")
        (self.session / "worktree" / "link2.txt").symlink_to(self.runs / "segreto.txt")
        listed = {f["path"] for f in visual_office.session_files(self.runs, "s1")}
        self.assertFalse({"link.txt", "worktree/link2.txt"} & listed)
        with self.assertRaises(urllib.error.HTTPError):
            self.get("/api/file?session=s1&path=worktree/link2.txt")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/api/file?session=s1&path=link.txt")
        self.assertEqual(cm.exception.code, 404)


class NomeSessioneSicuroTest(unittest.TestCase):
    """S28: il nome di una sessione arriva anche dalla pagina, e non deve mai portare fuori da runs/."""

    CATTIVI = ("../fuori", "a/b", "a\\b", "/etc", "..", ".nascosta", "", "   ", None, "con\0zero", "a\nb", "a\tb", "a\x1bb",
               "a\x7fb", "a\x85b", "spezzato\ud800")
    BUONI = ("ai-software-house-20261227-120000", "Sessione di prova", "s_1.2", "città", "l458 (2)", "a..b")

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.casa = Path(self.d.name).resolve()
        self.runs, self.fuori = self.casa / "runs", self.casa / "fuori"
        self.runs.mkdir()
        (self.fuori / "screens").mkdir(parents=True)
        (self.fuori / "llm").mkdir()
        (self.fuori / "rapporto.md").write_text("segreto")
        (self.fuori / "screens" / "1.png").write_bytes(b"png")
        self.prima = self.foto()

    def foto(self):
        """Tutto quello che c'è fuori da runs/, con il contenuto."""
        return {p.relative_to(self.casa).as_posix(): p.read_bytes() if p.is_file() else None
                for p in self.casa.rglob("*") if not p.is_relative_to(self.runs)}

    def collega(self):
        (self.runs / "porta").symlink_to(self.fuori, target_is_directory=True)

    def test_nome_cattivo_non_scrive_e_non_solleva(self):
        for nome in self.CATTIVI:
            with self.subTest(nome=nome):
                self.assertIsNone(visual_office.cartella_sessione(self.runs, nome))
                self.assertIs(visual_office.append_event(self.runs, {"session": nome, "phase": "say"}), False)
        self.assertEqual(self.foto(), self.prima)
        self.assertEqual(list(self.runs.iterdir()), [])

    def test_nomi_di_tutti_i_giorni_passano_come_prima(self):
        for nome in self.BUONI:
            with self.subTest(nome=nome):
                self.assertEqual(visual_office.safe_session(nome), nome)
                self.assertIs(visual_office.append_event(self.runs, {"session": nome, "phase": "say"}), True)
                self.assertEqual(read_events(self.runs, nome), [{"session": nome, "phase": "say"}])

    def test_collegamento_che_porta_fuori_non_si_scrive(self):
        self.collega()
        self.assertIs(visual_office.append_event(self.runs, {"session": "porta", "phase": "say"}), False)
        self.assertEqual(self.foto(), self.prima)

    def test_registro_che_e_un_collegamento_fuori_non_si_scrive(self):
        (self.runs / "s").mkdir()
        (self.runs / "s" / visual_office.EVENTS_FILE).symlink_to(self.fuori / "rapporto.md")
        self.assertIs(visual_office.append_event(self.runs, {"session": "s", "phase": "say"}), False)
        self.assertEqual(self.foto(), self.prima)

    def test_collegamento_che_porta_fuori_non_si_legge(self):
        self.collega()
        self.assertEqual(visual_office.session_files(self.runs, "porta"), [])
        self.assertIsNone(visual_office.resolve_session_file(self.runs, "porta", "rapporto.md"))
        self.assertIsNone(visual_office.Office(self.runs).latest_screenshot("porta"))

    def test_sessione_che_e_un_collegamento_a_un_altra_non_si_elenca(self):
        (self.runs / "vera").mkdir()
        (self.runs / "vera" / "rapporto.md").write_text("testo")
        (self.runs / "gemella").symlink_to(self.runs / "vera", target_is_directory=True)
        self.assertEqual([f["path"] for f in visual_office.session_files(self.runs, "vera")], ["rapporto.md"])
        self.assertEqual(visual_office.session_files(self.runs, "gemella"), [])

    def test_nome_con_un_carattere_di_controllo_non_si_legge(self):
        for nome in ("s\0", "s\n"):
            with self.subTest(nome=nome):
                self.assertEqual(visual_office.session_files(self.runs, nome), [])
                self.assertIsNone(visual_office.resolve_session_file(self.runs, nome, "rapporto.md"))
                self.assertIsNone(visual_office.Office(self.runs).latest_screenshot(nome))

    def test_prompt_di_una_sessione_che_porta_fuori_non_si_salva(self):
        self.collega()
        with mock.patch.object(visual_office, "RUNS_DIR", self.runs), mock.patch.object(visual_office, "_active", True), \
                mock.patch.dict(visual_office._session, {"session": "porta"}):
            self.assertIsNone(visual_office.save_prompt([{"role": "user", "content": "x"}]))
        self.assertEqual(self.foto(), self.prima)

    def test_prompt_non_si_salva_se_la_sottocartella_porta_fuori(self):
        (self.runs / "s").mkdir()
        (self.runs / "s" / "llm").symlink_to(self.fuori / "llm", target_is_directory=True)
        with mock.patch.object(visual_office, "RUNS_DIR", self.runs), mock.patch.object(visual_office, "_active", True), \
                mock.patch.dict(visual_office._session, {"session": "s"}):
            self.assertIsNone(visual_office.save_prompt([{"role": "user", "content": "x"}]))
        self.assertEqual(self.foto(), self.prima)

    def pagina(self):
        """Un ufficio vero, e una funzione che dà il testo di una pagina («» se risponde che non c'è)."""
        server = visual_office.serve(port=0, runs_dir=self.runs, watch=False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def leggi(strada):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}{strada}", timeout=10) as risposta:
                    return risposta.read().decode()
            except urllib.error.HTTPError as errore:
                errore.close()
                return ""
        return server.office, leggi

    PAGINE = ("/api/log?session={0}", "/api/log?session={0}&format=txt", "/api/session?session={0}", "/api/state?session={0}",
              "/api/orders?session={0}", "/api/event?session={0}&id=1", "/api/sessions", "/api/campaigns")

    def test_la_pagina_non_mostra_un_registro_che_sta_fuori(self):
        segreto = json.dumps({"phase": "session_start", "text": "SEGRETO", "task": "SEGRETO", "ts": 1}) + "\n"
        (self.fuori / visual_office.EVENTS_FILE).write_text(segreto)
        self.collega()  # tutta la cartella è un collegamento
        (self.runs / "registro").mkdir()  # solo il registro è un collegamento
        (self.runs / "registro" / visual_office.EVENTS_FILE).symlink_to(self.fuori / visual_office.EVENTS_FILE)
        visual_office.append_event(self.runs, {"session": "vera", "phase": "session_start", "text": "buongiorno", "ts": 1})
        office, leggi = self.pagina()
        self.assertEqual(list(office.sessions), ["vera"])
        self.assertIn("buongiorno", leggi("/api/log?session=vera"))
        for nome in ("porta", "registro"):
            for strada in self.PAGINE:
                with self.subTest(nome=nome, strada=strada):
                    self.assertNotIn("SEGRETO", leggi(strada.format(nome)))

    def test_registro_scambiato_con_un_collegamento_dopo_la_prima_lettura(self):
        visual_office.append_event(self.runs, {"session": "s", "phase": "start", "text": "vero", "ts": 1})
        (self.fuori / "altro.jsonl").write_text(json.dumps({"phase": "say", "text": "SEGRETO " * 20, "ts": 2}) + "\n")
        office, leggi = self.pagina()
        registro = self.runs / "s" / visual_office.EVENTS_FILE
        registro.unlink()
        registro.symlink_to(self.fuori / "altro.jsonl")
        self.assertEqual(office.scan(), 0)
        self.assertIsNone(office.full_event(office.recent[0]["id"], "s"))
        for strada in self.PAGINE:
            with self.subTest(strada=strada):
                self.assertNotIn("SEGRETO", leggi(strada.format("s")))

    def test_registro_ricreato_piu_corto_si_rilegge_dall_inizio(self):
        visual_office.append_event(self.runs, {"session": "s", "phase": "say", "text": "lungo " * 50, "ts": 1})
        office = visual_office.Office(self.runs)
        self.assertEqual(office.scan(), 1)
        (self.runs / "s" / visual_office.EVENTS_FILE).write_text(json.dumps({"phase": "say", "text": "corto", "ts": 2}) + "\n")
        self.assertEqual(office.scan(), 1)
        self.assertEqual(office.recent[-1]["text"], "corto")

    def test_evento_che_non_si_puo_scrivere_risponde_falso(self):
        a_giro: dict = {"session": "s", "phase": "say"}
        a_giro["se_stesso"] = a_giro
        profondo: list = []
        for _ in range(200_000):
            profondo = [profondo]
        self.assertIs(visual_office.append_event(self.runs, {"session": "s", "x": profondo}), False)
        for evento in (a_giro, {"session": "s", "text": "\ud800"}, {"session": "s", (1, 2): "chiave strana"}):
            with self.subTest(evento=str(evento)[:40].encode("ascii", "replace")):
                self.assertIs(visual_office.append_event(self.runs, evento), False)

    def test_l_ufficio_rifiuta_un_nome_con_il_byte_zero(self):
        server = visual_office.serve(port=0, runs_dir=self.runs, watch=False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        corpo = json.dumps({"session": "s\0", "phase": "say"}).encode()
        indirizzo = f"http://127.0.0.1:{server.server_address[1]}/api/event"
        richiesta = urllib.request.Request(indirizzo, corpo, {"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as errore:
            urllib.request.urlopen(richiesta, timeout=10)
        self.assertEqual(errore.exception.code, 400)
