"""Hook doc_nei_messaggi: un `land` da incollare non esce se mancano i documenti."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import doc_nei_messaggi as h  # noqa: E402

MSG = "Incolla: RAMO_BASE=sviluppo tools/session_sync.sh land hook-doc"


class TestDecidi(unittest.TestCase):
    def test_temi(self):
        self.assertEqual(h.temi_in(MSG + " e poi tools/session_sync.sh land altro e land hook-doc"), ["hook-doc", "altro"])
        self.assertEqual(h.temi_in("session_sync.sh land <tema>"), [])
        self.assertEqual(h.temi_in(None), [])

    def test_blocca_se_mancano_i_documenti(self):
        azione, motivo = h.decidi(MSG, lambda t: ["tools/a.py"])
        self.assertEqual(azione, "blocca")
        self.assertIn("docs/architettura/hook-doc-novita.md", motivo)
        self.assertIn("docs/guida/hook-doc-novita.md", motivo)

    def test_chiede_solo_il_documento_mancante(self):
        _, motivo = h.decidi(MSG, lambda t: ["tools/a.py", "docs/guida/x.md"])
        self.assertIn("docs/architettura/hook-doc-novita.md", motivo)
        self.assertNotIn("docs/guida/hook-doc-novita.md", motivo)

    def test_via_libera(self):
        self.assertIsNone(h.decidi(MSG, lambda t: ["tools/a.py", "docs/guida/x.md", "docs/architettura/y.md"]))
        self.assertIsNone(h.decidi(MSG, lambda t: ["tests/test_a.py"]))
        self.assertIsNone(h.decidi(MSG, lambda t: None))  # worktree che non c'è
        self.assertIsNone(h.decidi("nessun comando", lambda t: ["tools/a.py"]))


class TestDaEvento(unittest.TestCase):
    def test_testo_senza_comando(self):
        self.assertIsNone(h.da_evento({"tool_input": {"text": "ciao"}}))
        self.assertIsNone(h.da_evento({}))

    def test_usa_il_worktree(self):
        with mock.patch.object(h, "cambiati_nel_worktree", return_value=["tools/a.py"]) as m:
            risultato = h.da_evento({"cwd": "/x", "tool_input": {"text": MSG}})
        m.assert_called_once_with("/x", "hook-doc")
        self.assertEqual(risultato[0], "blocca")
        with mock.patch.object(h, "cambiati_nel_worktree", return_value=[]):
            self.assertIsNone(h.da_evento({"tool_input": {"message": MSG}}))


def _git(cartella, *argomenti):
    subprocess.run(["git", "-C", str(cartella), "-c", "user.email=a@b.c", "-c", "user.name=t", *argomenti],
                   check=True, capture_output=True)


class TestWorktree(unittest.TestCase):
    def test_file_cambiati_nel_worktree(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"RAMO_BASE": "main"}):
            radice = Path(d) / "repo"
            radice.mkdir()
            _git(radice, "init", "-q", "-b", "main")
            (radice / "a.txt").write_text("1")
            _git(radice, "add", ".")
            _git(radice, "commit", "-q", "-m", "uno")
            _git(radice, "update-ref", "refs/remotes/origin/main", "HEAD")
            self.assertIsNone(h.cambiati_nel_worktree(str(radice), "tema"))
            _git(radice, "worktree", "add", "-q", "-b", "ai/tema", str(radice / "work" / "tema"))
            lavoro = radice / "work" / "tema"
            (lavoro / "tools").mkdir()
            (lavoro / "tools" / "a.py").write_text("x = 1\n")
            _git(lavoro, "add", ".")
            _git(lavoro, "commit", "-q", "-m", "due")
            self.assertEqual(h.cambiati_nel_worktree(str(radice), "tema"), ["tools/a.py"])
            self.assertEqual(h.cambiati_nel_worktree(str(lavoro), "tema"), ["tools/a.py"])
            self.assertIsNone(h.cambiati_nel_worktree(d, "tema"))  # fuori da git

    def test_riga_di_comando(self):
        evento = {"hook_event_name": "PreToolUse", "cwd": str(HOOKS), "tool_name": "mcp__x__post_message",
                  "tool_input": {"text": "ciao"}}
        r = subprocess.run([sys.executable, str(HOOKS / "doc_nei_messaggi.py")], input=json.dumps(evento),
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
