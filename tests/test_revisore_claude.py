"""Test per tools.revisore."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tools.revisore


class TestDiffDelRamo(unittest.TestCase):
    def _setup_repo(self, d):
        subprocess.run(["git", "init"], cwd=d, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=d, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=d, check=True, capture_output=True)
        (Path(d) / "base.txt").write_text("base")
        subprocess.run(["git", "add", "."], cwd=d, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=d, check=True, capture_output=True)
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=d, check=True, capture_output=True)

    def test_ramo_valido(self):
        with tempfile.TemporaryDirectory() as d:
            self._setup_repo(d)
            subprocess.run(["git", "checkout", "-b", "ai/prova"], cwd=d, check=True, capture_output=True)
            (Path(d) / "nuovo.txt").write_text("nuovo")
            subprocess.run(["git", "add", "."], cwd=d, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "aggiunta"], cwd=d, check=True, capture_output=True)
            commit, diff = tools.revisore.diff_del_ramo(d, "prova")
            self.assertEqual(len(commit), 40)
            self.assertIn("nuovo.txt", diff)

    def test_ramo_inesistente(self):
        with tempfile.TemporaryDirectory() as d:
            self._setup_repo(d)
            with self.assertRaises(RuntimeError):
                tools.revisore.diff_del_ramo(d, "inesistente")


class TestChiamaClaude(unittest.TestCase):
    def test_modello_non_claude_raises(self):
        with mock.patch.object(tools.revisore, "MODELLO", "gpt-x"):
            with self.assertRaises(RuntimeError) as ctx:
                tools.revisore.chiama_claude("Revisore", [])
            self.assertIn("solo Claude", str(ctx.exception))

    def test_claude_code_ready_returns_motivo(self):
        with mock.patch.object(tools.revisore, "MODELLO", "claude-code/sonnet"):
            with mock.patch("model_gateway.configure"):
                with mock.patch("model_gateway.claude_code_ready", return_value="spento"):
                    with self.assertRaises(RuntimeError) as ctx:
                        tools.revisore.chiama_claude("Revisore", [])
                    self.assertIn("spento", str(ctx.exception))

    def test_success(self):
        with mock.patch.object(tools.revisore, "MODELLO", "claude-code/sonnet"):
            with mock.patch("model_gateway.configure"):
                with mock.patch("model_gateway.claude_code_ready", return_value=None):
                    with mock.patch("model_gateway.call_free_model", return_value="ok") as cfm:
                        result = tools.revisore.chiama_claude("Revisore", [])
                        self.assertEqual(result, "ok")
                        cfm.assert_called_with([], project_context={"name": "Revisore"}, chain=["claude-code/sonnet"])


if __name__ == "__main__":
    unittest.main()
