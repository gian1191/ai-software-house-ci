"""Test per tools/consegne_sessione.py

Usa una cartella temporanea, mai runs/ reale, mai fila-stato.txt reale.
"""
import json
import tempfile
import unittest
from pathlib import Path

from tools.consegne_sessione import consegna, _read_events, _extract_task, _extract_failed_checks, _extract_outcome_and_pr


class TestConsegneSessione(unittest.TestCase):
    def test_read_events_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sessione1"
            session_dir.mkdir()
            events = _read_events(session_dir)
            self.assertEqual(events, [])

    def test_read_events_broken_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sessione1"
            session_dir.mkdir()
            events_file = session_dir / "events.jsonl"
            events_file.write_text('{"type": "session_start", "task": "test"}\nrigarotta\n{"type": "say", "content": "ok"}', encoding="utf-8")
            events = _read_events(session_dir)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0]["type"], "session_start")
            self.assertEqual(events[1]["type"], "say")

    def test_extract_task(self):
        events = [
            {"type": "say", "content": "qualcosa"},
            {"type": "session_start", "task": "Il mio task"},
            {"type": "session_end", "outcome": "approved"},
        ]
        self.assertEqual(_extract_task(events), "Il mio task")

    def test_extract_failed_checks(self):
        events = [
            {"type": "say", "agent": "qa", "content": "❌ Test fallito"},
            {"type": "say", "agent": "checks", "content": "Tutto ok"},
            {"type": "say", "agent": "sonar", "content": "ERROR: quality gate failed"},
            {"type": "say", "agent": "dev", "content": "Ho finito"},
            {"type": "say", "agent": "qa", "content": "Controllo bloccato: mancano test"},
        ]
        errors = _extract_failed_checks(events)
        self.assertEqual(len(errors), 3)
        self.assertIn("[qa] ❌ Test fallito", errors)
        self.assertIn("[sonar] ERROR: quality gate failed", errors)
        self.assertIn("[qa] Controllo bloccato: mancano test", errors)

    def test_extract_outcome_and_pr(self):
        events = [
            {"type": "session_start", "task": "test"},
            {"type": "session_end", "outcome": "not_approved", "pr_url": "https://github.com/.../pull/1"},
        ]
        outcome, pr_url = _extract_outcome_and_pr(events)
        self.assertEqual(outcome, "not_approved")
        self.assertEqual(pr_url, "https://github.com/.../pull/1")

    def test_consegna_minimal_handoff(self):
        """Se events.jsonl manca, scrive handoff minimo senza sollevare."""
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            handoff_path = consegna(runs_dir, "sessione-vuota")
            self.assertTrue(handoff_path.exists())
            content = handoff_path.read_text(encoding="utf-8")
            self.assertIn("Handoff — sessione-vuota", content)
            self.assertIn("Eventi assenti/illeggibili", content)

    def test_consegna_full_handoff(self):
        """Test completo con task, errori, outcome, pr_url."""
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            session_dir = runs_dir / "sessione-completa"
            session_dir.mkdir()
            events_file = session_dir / "events.jsonl"
            events = [
                {"type": "session_start", "task": "Aggiungere login OAuth"},
                {"type": "say", "agent": "qa", "content": "❌ Test fallito: manca redirect"},
                {"type": "say", "agent": "checks", "content": "ERROR: lint failed"},
                {"type": "session_end", "outcome": "not_approved", "pr_url": "https://github.com/user/repo/pull/42"},
            ]
            events_file.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
            # worktree non esiste -> branch None
            handoff_path = consegna(runs_dir, "sessione-completa")
            content = handoff_path.read_text(encoding="utf-8")
            self.assertIn("**Lavoro:** Aggiungere login OAuth", content)
            self.assertIn("**Esito:** not_approved", content)
            self.assertIn("**Pull Request:** https://github.com/user/repo/pull/42", content)
            self.assertIn("Errori che hanno fermato i controlli", content)
            self.assertIn("❌ Test fallito: manca redirect", content)
            self.assertIn("ERROR: lint failed", content)

    def test_consegna_no_worktree(self):
        """Se worktree non esiste, il ramo non viene scritto."""
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            session_dir = runs_dir / "sessione-senza-wt"
            session_dir.mkdir()
            events_file = session_dir / "events.jsonl"
            events = [
                {"type": "session_start", "task": "Test"},
                {"type": "session_end", "outcome": "approved"},
            ]
            events_file.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
            handoff_path = consegna(runs_dir, "sessione-senza-wt")
            content = handoff_path.read_text(encoding="utf-8")
            self.assertNotIn("**Ramo:**", content)


if __name__ == "__main__":
    unittest.main()
