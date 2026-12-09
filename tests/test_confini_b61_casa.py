"""Confini di start_house.py e orchestrator.py che nessuna prova guardava (B61, rilievi R2-3.x e R2-1.x)."""
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import model_gateway
import orchestrator as orch
import start_house as sh
from tests.test_start_house_finto import config


class ControlloAbbonamento(unittest.TestCase):
    def test_la_chiave_api_non_arriva_a_claude_auth_status(self):
        cfg = config()
        cfg["models"]["claude_code"] = {"model": "opus", "roles": []}
        dentro = subprocess.CompletedProcess([], 0, json.dumps({"loggedIn": True}), "")
        with mock.patch.object(model_gateway, "configure"), \
                mock.patch.object(model_gateway, "claude_code_ready", return_value=None), \
                mock.patch.object(model_gateway, "claude_code_command", return_value="claude"), \
                mock.patch.dict(sh.os.environ, {"ANTHROPIC_API_KEY": "finta", "ALTRA": "resta"}), \
                mock.patch.object(sh.subprocess, "run", return_value=dentro) as esegui:
            sh.check_claude_code(cfg)
        ambiente = esegui.call_args.kwargs["env"]
        self.assertNotIn("ANTHROPIC_API_KEY", ambiente)
        self.assertEqual(ambiente["ALTRA"], "resta")
        self.assertEqual(esegui.call_args.args[0], ["claude", "auth", "status"])


class PuliziaDelleSessioni(unittest.TestCase):
    def pulisci(self, ramo):
        with tempfile.TemporaryDirectory() as d:
            casa = Path(d)
            (casa / "runs" / "a" / "worktree").mkdir(parents=True)
            (casa / "runs" / "a" / "finished").write_text("")
            chiamate = []

            def git(cartella, *argomenti, **kwargs):
                chiamate.append(argomenti)
                return "/proj/.git" if "--git-common-dir" in argomenti else ramo
            with mock.patch.object(orch, "HOUSE_DIR", casa), mock.patch.object(orch.workspace, "git", side_effect=git), \
                    mock.patch.object(orch.workspace, "remove_worktree", return_value=""), \
                    mock.patch.object(orch.workspace, "file_non_salvati", return_value=[]), \
                    mock.patch.object(orch.workspace, "sha_su_github", return_value=None), \
                    redirect_stdout(io.StringIO()):
                orch.clean_sessions()
        return [c for c in chiamate if c[:1] == ("branch",)]

    def test_con_la_testa_staccata_non_si_cancella_nessun_ramo(self):
        self.assertEqual(self.pulisci("HEAD"), [])

    def test_con_un_ramo_vero_si_cancella_quello(self):
        chiamate = self.pulisci("ai/lavoro")
        self.assertEqual(len(chiamate), 1)
        self.assertIn(chiamate[0][1], ("-d", "-D"))  # B35 ha cambiato -D in -d: qui conta che si cancelli quel ramo
        self.assertEqual(chiamate[0][-1], "ai/lavoro")


if __name__ == "__main__":
    unittest.main()
