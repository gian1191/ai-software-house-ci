"""Claude con l'abbonamento (Claude Code): chiamate, errori e blocchi (spostati da test_house.py senza cambiarli)."""

import json
import os
import subprocess
import tempfile
import sys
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
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: E402,F401
from tests.test_house import FakeCompletions  # noqa: E402


class ClaudeCodeTest(unittest.TestCase):
    """L'abbonamento passa dal CLI: spento di default, mai con la chiave API, mai con i tool."""

    def setUp(self):
        self.saved = (dict(model_gateway.CLAUDE_CODE), model_gateway._client)
        model_gateway._cooldown_until.clear()
        cartella_pausa = tempfile.mkdtemp()
        self.cartella_pausa = Path(cartella_pausa)
        patcher = mock.patch.object(model_gateway, "PAUSA_RUNS", Path(cartella_pausa))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.free = FakeCompletions({"free": "gratis"})
        model_gateway._client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(with_raw_response=self.free)))
        self.runs = []

    def tearDown(self):
        model_gateway.CLAUDE_CODE.clear()
        model_gateway.CLAUDE_CODE.update(self.saved[0])
        model_gateway._client = self.saved[1]
        model_gateway._cooldown_until.clear()

    def fake_run(self, result: dict, returncode=0):
        def run(command, **kwargs):
            self.runs.append((command, kwargs))
            return SimpleNamespace(stdout=__import__("json").dumps(result), stderr="", returncode=returncode)
        return mock.patch.multiple(model_gateway.subprocess, run=run), \
            mock.patch.object(model_gateway.shutil, "which", return_value="/usr/local/bin/claude")

    def complete(self, result, chain, returncode=0, **kwargs):
        run_patch, which_patch = self.fake_run(result, returncode)
        with run_patch, which_patch, mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-segreta"}), \
                mock.patch.object(model_gateway, "_save_cooldowns"):
            return model_gateway._complete([{"role": "system", "content": "sei il PM"},
                                            {"role": "user", "content": "piano?"}], chain, **kwargs)

    def test_disabled_by_default_stays_free(self):
        reply = self.complete({"result": "dall'abbonamento"}, ["claude-code/opus", "free"])
        self.assertEqual(reply.content, "gratis")
        self.assertEqual(self.runs, [])

    def test_enabled_uses_cli_without_api_key(self):
        model_gateway.configure(claude_code={"enabled": True})
        reply = self.complete({"result": "dall'abbonamento", "is_error": False,
                               "usage": {"input_tokens": 5, "output_tokens": 7}}, ["claude-code/opus", "free"])
        self.assertEqual(reply.content, "dall'abbonamento")
        command, kwargs = self.runs[0]
        self.assertEqual(command[command.index("--model") + 1], "opus")
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertEqual(command[command.index("--system-prompt") + 1], "sei il PM")
        self.assertEqual(kwargs["input"], "piano?")
        self.assertNotIn("ANTHROPIC_API_KEY", kwargs["env"])
        self.assertFalse(model_gateway.is_claude("claude-code/opus"))  # niente budget API

    def test_tool_turns_skip_cli(self):
        model_gateway.configure(claude_code={"enabled": True})
        reply = self.complete({"result": "no"}, ["claude-code/opus", "free"], tools=[])
        self.assertEqual(reply.content, "gratis")
        self.assertEqual(self.runs, [])

    def test_usage_limit_falls_back_and_cools_down(self):
        model_gateway.configure(claude_code={"enabled": True})
        reply = self.complete({"result": "Claude usage limit reached", "is_error": True},
                              ["claude-code/opus", "free"], returncode=1)
        self.assertEqual(reply.content, "gratis")
        self.assertGreater(model_gateway._cooldown_until["claude-code/opus"],
                           __import__("time").time() + 1000)
        self.assertTrue((self.cartella_pausa / "PAUSA-CLAUDE.json").is_file())

    def test_missing_cli_stays_free(self):
        model_gateway.configure(claude_code={"enabled": True, "command": "claude-inesistente"})
        with mock.patch.object(model_gateway.shutil, "which", return_value=None):
            reply = model_gateway._complete([{"role": "user", "content": "x"}], ["claude-code/opus", "free"])
        self.assertEqual(reply.content, "gratis")

    def test_command_line_choice_overrides_config(self):
        import start_house
        config = orch.load_config(Path(tempfile.gettempdir()))
        with mock.patch.object(model_gateway, "_save_cooldowns"):
            start_house.apply_model_choice(config, "opus", "Developer_Agent, QA_Agent", False)
        self.assertEqual(config["models"]["claude_code"],
                         {**config["models"]["claude_code"], "enabled": True, "model": "opus",
                          "roles": ["Developer_Agent", "QA_Agent"]})
        config["models"]["anthropic"]["enabled"] = True
        start_house.apply_model_choice(config, None, "*", True)
        self.assertFalse(config["models"]["claude_code"]["enabled"] or config["models"]["anthropic"]["enabled"])

    def test_finds_desktop_app_claude_when_path_has_none(self):
        with tempfile.TemporaryDirectory() as home:
            for version in ("2.1.99", "2.1.308"):
                binary = Path(home, model_gateway.DESKTOP_CLAUDE_GLOB.replace("*", version, 1).replace("*", "abc"))
                binary.parent.mkdir(parents=True)
                binary.write_text("")
                binary.chmod(0o755)
            model_gateway.configure(claude_code={"command": "claude"})
            with mock.patch.object(model_gateway.shutil, "which", return_value=None), \
                    mock.patch.object(model_gateway.Path, "home", return_value=Path(home)):
                self.assertIn("/2.1.308/", model_gateway.claude_code_command())

    def test_transcript_keeps_history(self):
        system, prompt = model_gateway.to_transcript([
            {"role": "system", "content": "s"}, {"role": "user", "content": "uno"},
            {"role": "assistant", "content": "due"}, {"role": "user", "content": "tre"}])
        self.assertEqual(system, "s")
        self.assertIn("### Assistente\ndue", prompt)
        self.assertTrue(prompt.endswith("### Utente\ntre"))

    def test_role_limits_subscription_first(self):
        models = {"chain": ["free"], "roles": {orch.DEV: {}},
                  "anthropic": {"enabled": True, "model": "claude-opus-5-5", "roles": ["*"]},
                  "claude_code": {"enabled": True, "model": "opus", "roles": [orch.DEV]}}
        self.assertEqual(orch.role_limits(models)[orch.DEV]["chain"],
                         ["claude-code/opus", "claude-opus-5-5", "free"])


if __name__ == "__main__":
    unittest.main()
