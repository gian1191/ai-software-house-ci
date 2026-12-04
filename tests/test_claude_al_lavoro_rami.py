"""claude_al_lavoro: rami rari (messaggi dei thread, titoli, errori di lettura, lock di pubblicazione)."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import claude_al_lavoro as cl


def scrivi_jsonl(percorso: Path, records):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


class LetturaTest(unittest.TestCase):
    def test_tail_file_mancante_e_file_grande(self):
        self.assertEqual(cl._tail_records(Path("/non/esiste.jsonl")), [])
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.jsonl"
            p.write_text("\n".join(json.dumps({"n": i}) for i in range(50)) + "\nnon json\n")
            with mock.patch.object(cl, "TAIL_BYTES", 100):
                righe = cl._tail_records(p)
            self.assertTrue(0 < len(righe) < 50)
            self.assertEqual(righe[-1], {"n": 49})

    def test_testi_dei_messaggi(self):
        self.assertEqual(cl._user_text({"content": "ciao"}), "ciao")
        self.assertEqual(cl._user_text({"content": [{"type": "image"}, {"type": "text", "text": "x"}]}), "x")
        self.assertEqual(cl._user_text({"content": [{"type": "image"}]}), "")
        self.assertEqual(cl._user_text({"content": 5}), "")
        self.assertEqual(cl._result_text({"content": "r"}), "r")
        self.assertEqual(cl._result_text({"content": [{"text": "a"}, "x", {"text": "b"}]}), "a b")
        self.assertEqual(cl._result_text({"content": None}), "")

    def test_parlato_dagli_strumenti_hearthbot(self):
        self.assertEqual(cl._spoken_by_tool("Bash", {"command": "ls"}), "")
        self.assertEqual(cl._spoken_by_tool("mcp__hearthbot__post_message", "non dict"), "")
        self.assertEqual(cl._spoken_by_tool("mcp__hearthbot__request_decision", {}), "?")
        self.assertEqual(cl._spoken_by_tool("mcp__hearthbot__request_decision", {"question": "Q"}), "Q")
        self.assertEqual(cl._spoken_by_tool("mcp__hearthbot__post_widget", {"text": "T"}), "T")
        self.assertEqual(cl._spoken_by_tool("mcp__hearthbot__react", {"text": "T"}), "")

    def test_describe_tool_senza_argomenti_utili(self):
        self.assertEqual(cl.describe_tool("Task", None), "Task")
        self.assertEqual(cl.describe_tool("Bash", {"command": "ls  -l"}), "Bash: ls -l")

    def test_riassunto_con_risultati_e_stato_risolto(self):
        records = [
            {"type": "user", "cwd": "/w", "message": {"content": "fai <b>questo</b>"}},
            {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [
                "non un blocco",
                {"type": "tool_use", "name": "mcp__hearthbot__post_message", "input": {"text": "Va bene?"}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "content": '{"resolved": true}'}]}},
        ]
        info = cl.summarize_records(records)
        self.assertEqual((info["asked"], info["said"], info["cwd"]), ("fai questo", "Va bene?", "/w"))
        self.assertTrue(info["resolved"])
        self.assertTrue(info["question"])
        records.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": '{"resolved":false}'}]}})
        self.assertFalse(cl.summarize_records(records)["resolved"])
        records.append({"type": "user", "message": {"content": "nuova richiesta"}})
        info = cl.summarize_records(records)
        self.assertEqual(info["asked"], "nuova richiesta")
        self.assertFalse(info["question"])

    def test_riassunto_testo_dell_assistente(self):
        info = cl.summarize_records([{"type": "assistant", "message": {"stop_reason": "end_turn", "content": [
            {"type": "text", "text": "Fatto?"}, {"type": "text", "text": "  "}]}}])
        self.assertEqual((info["said"], info["waiting"], info["question"]), ("Fatto?", True, True))

    def test_processi_vivi(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t)
            (cartella / "sessions").mkdir()
            (cartella / "sessions" / "a.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "S1"}))
            (cartella / "sessions" / "b.json").write_text("non json")
            (cartella / "sessions" / "c.json").write_text(json.dumps({"sessionId": "S3"}))
            self.assertEqual(cl._live_pids(cartella), {"S1": os.getpid()})


class TitoliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cartella = Path(self.tmp.name)
        (self.cartella / "a" / "b").mkdir(parents=True)

    def scrivi(self, nome, contenuto):
        (self.cartella / "a" / "b" / nome).write_text(contenuto, encoding="utf-8")

    def test_titoli_e_stati_saltano_file_rotti(self):
        self.scrivi("local_1.json", json.dumps({"cliSessionId": "S1", "title": "Titolo", "isArchived": True,
                                                "postTurnSummary": {"status_category": "completed"}}))
        self.scrivi("local_2.json", "non json")
        self.scrivi("local_3.json", json.dumps(["lista"]))
        self.scrivi("local_4.json", json.dumps({"title": "senza id"}))
        self.scrivi("local_5.json", json.dumps({"cliSessionId": "S5", "postTurnSummary": "stringa"}))
        self.assertEqual(cl.titoli_dei_thread(self.cartella), {"S1": "Titolo"})
        self.assertEqual(cl.stato_dei_thread(self.cartella), {
            "S1": {"archiviato": True, "categoria": "completed"},
            "S5": {"archiviato": False, "categoria": ""}})

    def test_titolo_dalla_prima_richiesta(self):
        cl._TITOLI_PRIMA.clear()
        p = self.cartella / "t.jsonl"
        scrivi_jsonl(p, [{"type": "assistant", "message": {}}, {"type": "user", "message": {"content": "x " * 60 + ". fine"}}])
        titolo = cl.titolo_dalla_prima_richiesta(p)
        self.assertTrue(titolo.endswith("…"))
        self.assertIs(cl._TITOLI_PRIMA[str(p)], titolo)
        self.assertIs(cl.titolo_dalla_prima_richiesta(p), titolo)  # dalla memoria
        automatico = self.cartella / "u.jsonl"
        scrivi_jsonl(automatico, [{"type": "user", "message": {"content": cl._FRASI_AUTOMATICHE[0]}}])
        self.assertEqual(cl.titolo_dalla_prima_richiesta(automatico), "")
        self.assertEqual(cl.titolo_dalla_prima_richiesta(self.cartella / "manca.jsonl"), "")
        cl._TITOLI_PRIMA.clear()

    def test_titolo_vero(self):
        self.assertEqual(cl._titolo_vero("Nome", Path("x")), "Nome")
        with mock.patch.object(cl, "titolo_dalla_prima_richiesta", return_value="Dalla richiesta"):
            self.assertEqual(cl._titolo_vero("", Path("x")), "Dalla richiesta")
            self.assertEqual(cl._titolo_vero("Remote Control session 3", Path("x")), "Dalla richiesta")
        with mock.patch.object(cl, "titolo_dalla_prima_richiesta", return_value=""):
            self.assertEqual(cl._titolo_vero("Local session 1", Path("x")), "Local session 1")


class SessioniTest(unittest.TestCase):
    def test_sessioni_filtri(self):
        with tempfile.TemporaryDirectory() as t:
            claude = Path(t)
            ora = 1_800_000_000.0

            def thread(nome, records, eta):
                p = claude / "projects" / "prog" / f"{nome}.jsonl"
                scrivi_jsonl(p, records)
                os.utime(p, (ora - eta, ora - eta))

            lavora = [{"type": "user", "message": {"content": "fai"}}]
            risolto = [{"type": "user", "message": {"content": [{"type": "tool_result", "content": '{"resolved":true}'}]}}]
            attesa = [{"type": "assistant", "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok?"}]}}]
            thread("attivo", lavora, 5)
            thread("archiviato", lavora, 5)
            thread("risolto", risolto, cl.ACTIVE_SECONDS + 10)
            thread("attesa-chiusa", attesa, cl.ACTIVE_SECONDS + 10)
            thread("morto", lavora, cl.ACTIVE_SECONDS + 10)
            thread("fermo-vivo", lavora, cl.ACTIVE_SECONDS + 10)
            thread("attesa-viva", attesa, cl.ACTIVE_SECONDS + 10)
            with mock.patch.object(cl, "_live_pids", return_value={"fermo-vivo": 1, "attesa-viva": 2}), \
                    mock.patch.object(cl, "titoli_dei_thread", return_value={"attivo": "Il titolo"}), \
                    mock.patch.object(cl, "stato_dei_thread", return_value={"archiviato": {"archiviato": True}, "attesa-chiusa": {"categoria": "completed"}}), \
                    mock.patch.object(cl, "titolo_dalla_prima_richiesta", return_value=""):
                risultato = {s["id"]: s for s in cl.sessions(claude, now=ora)}
        self.assertEqual(set(risultato), {"attivo", "fermo-vivo", "attesa-viva"})
        self.assertEqual(risultato["attivo"]["stato"], "lavora")
        self.assertEqual(risultato["attivo"]["titolo"], "Il titolo")
        self.assertEqual(risultato["fermo-vivo"]["stato"], "ferma")
        self.assertEqual(risultato["attesa-viva"]["stato"], "attesa")


class PubblicazioneTest(unittest.TestCase):
    def test_git_che_non_parte(self):
        with mock.patch.object(cl.subprocess, "run", side_effect=OSError("no git")):
            self.assertEqual(cl._git(Path("."), "status"), "")

    def test_chi_tiene_il_lock(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            self.assertIsNone(cl._lock_holder(root))
            lock = root / ".git" / "session-sync.lock"
            lock.mkdir(parents=True)
            (lock / "pid").write_text(str(os.getpid()))
            ps = subprocess.CompletedProcess([], 0, "01:02 bash session_sync.sh land mio-tema\n", "")
            with mock.patch.object(cl.subprocess, "run", return_value=ps):
                self.assertEqual(cl._lock_holder(root), {"tema": "mio-tema", "da": "01:02"})
            ps = subprocess.CompletedProcess([], 0, "", "")
            with mock.patch.object(cl.subprocess, "run", return_value=ps):
                self.assertEqual(cl._lock_holder(root), {"tema": "", "da": ""})

    def test_pr_finita(self):
        self.assertTrue(cl._pr_finita("pr-5", {5}))
        self.assertFalse(cl._pr_finita("pr-5", {6}))
        self.assertFalse(cl._pr_finita("altro", {5}))

    def test_publishing_coda_e_commit(self):
        elenco = ("worktree /repo\n\nworktree /repo/work/uno\nHEAD abc\n\nworktree /repo/work/pr-5\n\n"
                  "worktree /repo/work/gone\n\nworktree /repo/work/pulito")

        def git(root, *args):
            if args[:2] == ("worktree", "list"):
                return elenco
            if args[0] == "log":
                return "abc\x1fAutore\x1f2 ore fa\x1fTitolo del commit\nsolo-sha"
            path = args[1]
            if args[2] == "rev-list":
                return "2\n" if path.endswith("uno") else "0\n"
            if args[2:4] == ("status", "-sb"):
                return "## ramo...origin/x [gone]\n" if path.endswith("gone") else "## ramo\n"
            if args[2:4] == ("status", "--porcelain"):
                return " M file.py\n?? .venv/\n" if path.endswith("uno") else ""
            return ""

        with mock.patch.object(cl, "_git", side_effect=git), \
                mock.patch.object(cl, "_lock_holder", return_value={"tema": "uno", "da": "1:00"}), \
                mock.patch.object(cl.pr_chiuse_numeri, "numeri", return_value={5}), \
                mock.patch.object(cl.pr_da_seguire, "elenco", return_value=["PR"]):
            r = cl.publishing(Path("/repo"))
        self.assertEqual(r["coda"], [{"tema": "uno", "commit": 2, "modifiche": 1, "in_corso": True}])
        self.assertEqual(r["commit"][0]["titolo"], "Titolo del commit")
        self.assertEqual(r["commit"][1]["sha"], "solo-sha")
        self.assertEqual(r["pr_aperte"], ["PR"])


if __name__ == "__main__":
    unittest.main()
