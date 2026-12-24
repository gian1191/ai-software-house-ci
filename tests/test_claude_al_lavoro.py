"""La vista «Claude al lavoro» legge lo stato delle sessioni dai file locali."""
import json
import os
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

from tools import claude_al_lavoro as cal

OFFICE = Path("templates/office")


def write_session(root: Path, sid: str, records: list[dict], age: float = 5):
    folder = root / "projects" / "-Users-x-proj"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    old = time.time() - age
    os.utime(path, (old, old))


USER = {"type": "user", "cwd": "/Users/x/proj/work/tema", "message": {"role": "user", "content": "<relay><note>fai X</note></relay>"}}
TOOL = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "tool_use",
        "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls -la"}}]}}
DONE = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "end_turn",
        "content": [{"type": "text", "text": "Fatto."}]}}
ASK = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "end_turn",
       "content": [{"type": "text", "text": "Quale ramo tengo?"}]}}
RESOLVED = {"type": "user", "message": {"role": "user", "content": [
    {"type": "tool_result", "content": [{"type": "text", "text": '{"thread_id":"x","resolved":true}'}]}]}}
HEARTH_ASK = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "end_turn", "content": [
    {"type": "tool_use", "name": "mcp__hearthbot__post_message", "input": {"text": "Lo unisco?"}}]}}


class TestClaudeAlLavoro(unittest.TestCase):
    def test_active_session_shows_last_tool_and_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_session(Path(tmp), "a", [USER, TOOL])
            [s] = cal.sessions(Path(tmp))
        self.assertEqual(s["stato"], "lavora")
        self.assertEqual(s["strumento"], "Bash: ls -la")
        self.assertEqual(s["richiesta"], "fai X")
        self.assertEqual(s["cartella"], "tema")

    def test_finished_turn_is_waiting_only_if_process_alive(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_session(Path(tmp), "a", [USER, ASK], age=500)
            write_session(Path(tmp), "b", [USER, TOOL], age=1000)
            write_session(Path(tmp), "c", [USER, DONE], age=500)
            sessioni = Path(tmp) / "sessions"
            sessioni.mkdir()
            (sessioni / "a.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "a"}), encoding="utf-8")
            (sessioni / "b.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "b"}), encoding="utf-8")
            write_session(Path(tmp), "d", [USER, TOOL], age=1000)  # interrotta e senza processo vivo
            by_id = {s["id"]: s for s in cal.sessions(Path(tmp))}
        self.assertEqual(by_id["a"]["stato"], "attesa")
        self.assertEqual(by_id["b"]["stato"], "ferma")  # interrotta ma ancora aperta: si vede
        self.assertNotIn("d", by_id)  # interrotta e chiusa: non compare più
        self.assertNotIn("c", by_id)  # chiusa a turno finito: non compare

    def test_waiting_hidden_if_archived_closed_or_too_old(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for sid, age in (("viva", 300), ("arch", 300), ("chiusa", 300), ("vecchia", cal.ATTESA_MAX_SECONDS + 60)):
                write_session(root, sid, [USER, ASK], age=age)
            (root / "sessions").mkdir()
            for sid in ("viva", "arch", "chiusa", "vecchia"):
                (root / "sessions" / f"{sid}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid}), encoding="utf-8")
            stati = {"arch": {"archiviato": True, "categoria": ""},
                     "chiusa": {"archiviato": False, "categoria": "completed"},
                     "viva": {"archiviato": False, "categoria": "blocked"}}
            with unittest.mock.patch.object(cal, "stato_dei_thread", return_value=stati):
                by_id = {s["id"]: s for s in cal.sessions(root)}
        self.assertEqual(list(by_id), ["viva"])
        self.assertEqual(by_id["viva"]["stato"], "attesa")

    def test_waiting_needs_open_question_and_not_resolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_session(root, "domanda", [USER, HEARTH_ASK], age=300)
            write_session(root, "affermazione", [USER, DONE], age=300)
            write_session(root, "risolto", [USER, ASK, RESOLVED, DONE], age=300)
            (root / "sessions").mkdir()
            for sid in ("domanda", "affermazione", "risolto"):
                (root / "sessions" / f"{sid}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid}), encoding="utf-8")
            by_id = {s["id"]: s for s in cal.sessions(root)}
        self.assertEqual(list(by_id), ["domanda"])

    def test_stato_dei_thread_reads_archived_and_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "a" / "b"
            cartella.mkdir(parents=True)
            (cartella / "local_1.json").write_text(json.dumps(
                {"cliSessionId": "x", "isArchived": True, "postTurnSummary": {"status_category": "completed"}}), encoding="utf-8")
            self.assertEqual(cal.stato_dei_thread(Path(tmp)), {"x": {"archiviato": True, "categoria": "completed"}})

    def test_very_old_sessions_are_hidden_and_broken_lines_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_session(Path(tmp), "old", [USER], age=cal.RECENT_SECONDS + 60)
            folder = Path(tmp) / "projects" / "-Users-x-proj"
            (folder / "rotto.jsonl").write_text("non json\n{\n", encoding="utf-8")
            ids = [s["id"] for s in cal.sessions(Path(tmp))]
        self.assertEqual(ids, ["rotto"])

    def test_ui_has_tab_and_endpoint(self):
        self.assertNotIn('data-tab="claude"', (OFFICE / "index.html").read_text(encoding="utf-8"))
        self.assertIn('data-filter="claude"', (OFFICE / "index.html").read_text(encoding="utf-8"))
        self.assertIn("/api/claude", (OFFICE / "office.js").read_text(encoding="utf-8"))
        self.assertIn("/api/claude", Path("tools/visual_office.py").read_text(encoding="utf-8"))




class TestPubblicazione(unittest.TestCase):
    def test_publishing_lists_recent_commits_of_main(self):
        data = cal.publishing(Path("."))
        self.assertEqual(set(data), {"lock", "coda", "commit", "pr_aperte"})
        self.assertTrue(all({"sha", "autore", "quando", "titolo"} <= set(c) for c in data["commit"]))

    def test_ui_wires_publishing(self):
        self.assertIn("/api/pubblicazione", (OFFICE / "office.js").read_text(encoding="utf-8"))
        self.assertIn("/api/pubblicazione", Path("tools/visual_office.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


class TestCodaSenzaRami(unittest.TestCase):
    def test_ramo_con_remoto_sparito_e_venv_non_sono_in_coda(self):
        import subprocess, tempfile
        def g(cwd, *a):
            return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            g(t, "init", "-q", "-b", "main", "o")
            o = t / "o"
            g(o, "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "x")
            g(o, "update-ref", "refs/remotes/origin/main", "HEAD")
            wt = o / "work" / "tema"
            g(o, "worktree", "add", "-q", "-b", "ai/tema", str(wt))
            (wt / ".venv").symlink_to(o)
            self.assertEqual(cal.publishing(o)["coda"], [])

    def test_la_cartella_principale_non_e_un_tema_nemmeno_sotto_un_altra_work(self):
        elenco = "worktree /r/work/prova/casa\n\nworktree /r/work/prova/casa/work/tema"
        risposte = {"worktree": elenco, "log": ""}
        with unittest.mock.patch.object(cal, "_git", lambda _r, *a: risposte.get(a[0], "1\n" if "rev-list" in a else "")), \
                unittest.mock.patch.object(cal, "_lock_holder", lambda _r: None), \
                unittest.mock.patch.object(cal.pr_da_seguire, "elenco", lambda: []), \
                unittest.mock.patch.object(cal.pr_chiuse_numeri, "numeri", set):
            self.assertEqual([c["tema"] for c in cal.publishing(Path("/r/work/prova/casa"))["coda"]], ["tema"])
