"""Chiamate a Claude: risposte, errori e ripartenze (spostati da test_house.py senza cambiarli)."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))
# Nei test la cascata fa un solo giro: niente attese tra un giro e l'altro.
os.environ["GATEWAY_RETRY_DELAYS"] = ""
os.environ["GATEWAY_PROVIDER_STATUS"] = "0"  # niente chiamate a FreeLLMAPI nei test

import model_gateway  # noqa: E402
import orchestrator as orch  # noqa: E402
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: E402,F401
from tests.test_house import FakeClaude, FakeCompletions  # noqa: E402


class ClaudeTest(unittest.TestCase):
    """Claude è a pagamento: senza chiave o spento si resta sui modelli gratuiti."""

    def setUp(self):
        self.saved = (dict(model_gateway.ANTHROPIC), model_gateway._client, model_gateway._claude_client,
                      dict(model_gateway.USAGE), dict(model_gateway.USAGE["by_model"]))
        model_gateway._cooldown_until.clear()
        model_gateway.USAGE.update(calls=0, prompt_tokens=0, completion_tokens=0, by_model={})
        self.free = FakeCompletions({"free": "gratis"})
        model_gateway._client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(with_raw_response=self.free)))

    def tearDown(self):
        anthropic_cfg, model_gateway._client, model_gateway._claude_client, usage, by_model = self.saved
        model_gateway.ANTHROPIC.clear()
        model_gateway.ANTHROPIC.update(anthropic_cfg)
        model_gateway.USAGE.update(usage, by_model=by_model)

    def use_claude(self, content, stop_reason="end_turn"):
        fake = FakeClaude(content, stop_reason)
        model_gateway._claude_client = SimpleNamespace(messages=fake)
        return fake

    def test_disabled_by_default_stays_free(self):
        claude = self.use_claude([SimpleNamespace(type="text", text="a pagamento")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}):
            self.assertEqual(model_gateway._complete([], ["claude-opus-5-5", "free"]).content, "gratis")
        self.assertEqual(claude.requests, [])

    def test_without_key_stays_free(self):
        model_gateway.configure(anthropic={"enabled": True})
        claude = self.use_claude([SimpleNamespace(type="text", text="a pagamento")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            self.assertEqual(model_gateway._complete([], ["claude-opus-5-5", "free"]).content, "gratis")
        self.assertEqual(claude.requests, [])

    def test_enabled_uses_claude_and_counts_cost(self):
        model_gateway.configure(anthropic={"enabled": True, "budget_usd": 1.0})
        self.use_claude([SimpleNamespace(type="text", text="ciao da Claude")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}):
            self.assertEqual(model_gateway._complete([], ["claude-opus-5-5", "free"]).content, "ciao da Claude")
        self.assertAlmostEqual(model_gateway.claude_cost(), (1000 * 4 + 100 * 20) / 1_000_000)
        self.assertEqual(self.free.calls, [])

    def test_budget_exhausted_falls_back_to_free(self):
        model_gateway.configure(anthropic={"enabled": True, "budget_usd": 0.001})
        model_gateway._record_usage("claude-opus-5-5", SimpleNamespace(prompt_tokens=1000, completion_tokens=0))
        claude = self.use_claude([SimpleNamespace(type="text", text="a pagamento")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}), \
                mock.patch.object(model_gateway, "MODEL_CHAIN", ["free"]):
            # solo Claude in cascata e budget finito: si torna alla cascata gratuita
            self.assertEqual(model_gateway._complete([], ["claude-opus-5-5"]).content, "gratis")
        self.assertEqual(claude.requests, [])

    def test_no_credits_falls_back_and_stops_retrying(self):
        import anthropic
        import httpx2
        model_gateway.configure(anthropic={"enabled": True})
        response = httpx2.Response(400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        no_credits = anthropic.BadRequestError("Your credit balance is too low", response=response, body=None)
        claude = SimpleNamespace(calls=0)

        def create(**request):
            claude.calls += 1
            raise no_credits
        model_gateway._claude_client = SimpleNamespace(messages=SimpleNamespace(create=create))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}), \
                mock.patch.object(model_gateway, "_save_cooldowns"):
            for _ in range(3):
                self.assertEqual(model_gateway._complete([], ["claude-opus-5-5", "free"]).content, "gratis")
        self.assertEqual(claude.calls, 1)  # dopo il primo errore Claude passa in fondo alla cascata
        model_gateway._cooldown_until.clear()

    def test_provider_bad_request_puts_model_in_pause(self):
        import httpx2
        from openai import BadRequestError
        request = httpx2.Request("POST", "https://router/v1/chat/completions")

        def rejected(text):
            body = {"error": {"message": text}}
            return BadRequestError(text, response=httpx2.Response(400, request=request), body=body)
        bad = rejected("All routed providers rejected the request as invalid. Attempt trail: "
                       "ovh/Qwen3.5 key1: provider_bad_request.")
        self.assertTrue(model_gateway._provider_rejects(bad))
        self.assertFalse(model_gateway._provider_rejects(rejected("prompt too large: provider_bad_request")))
        self.assertFalse(model_gateway._provider_rejects(rejected("altro errore")))
        self.assertFalse(model_gateway._provider_rejects(ValueError("provider_bad_request")))

    def test_refusal_falls_back(self):
        model_gateway.configure(anthropic={"enabled": True})
        self.use_claude([], stop_reason="refusal")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}):
            self.assertEqual(model_gateway._complete([], ["claude-opus-5-5", "free"]).content, "gratis")

    def test_tool_calls_round_trip(self):
        model_gateway.configure(anthropic={"enabled": True})
        claude = self.use_claude([SimpleNamespace(type="tool_use", id="toolu_1", name="tap", input={"x": 3})])
        messages = [{"role": "system", "content": "sei il QA"}, {"role": "user", "content": "prova"},
                    {"role": "assistant", "content": "", "tool_calls": [
                        {"id": "call:1", "type": "function", "function": {"name": "look", "arguments": "{}"}},
                        {"id": "call:2", "type": "function", "function": {"name": "look", "arguments": "{}"}}]},
                    {"role": "tool", "tool_call_id": "call:1", "content": "schermata A"},
                    {"role": "tool", "tool_call_id": "call:2", "content": "schermata B"}]
        tools = [{"type": "function", "function": {"name": "tap", "description": "tocca",
                                                    "parameters": {"type": "object", "properties": {}}}}]
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}):
            reply = model_gateway.call_free_model_with_tools(messages, tools, chain=["claude-opus-5-5"])
        self.assertEqual(reply["tool_calls"][0]["function"], {"name": "tap", "arguments": '{"x": 3}'})
        request = claude.requests[0]
        self.assertEqual(request["system"], "sei il QA")
        self.assertEqual(request["tools"][0]["input_schema"], {"type": "object", "properties": {}})
        assistant, results = request["messages"][1], request["messages"][2]
        self.assertEqual([b["id"] for b in assistant["content"]], ["call_1", "call_2"])
        self.assertEqual([b["tool_use_id"] for b in results["content"]], ["call_1", "call_2"])
        self.assertNotIn("temperature", request)

    def test_role_limits_put_claude_first_only_when_enabled(self):
        models = {"chain": ["free"], "roles": {orch.DEV: {"max_chars": 1}, orch.QA: {}},
                  "anthropic": {"enabled": False, "model": "claude-opus-5-5", "roles": ["*"]}}
        self.assertNotIn("chain", orch.role_limits(models)[orch.DEV])
        models["anthropic"]["enabled"] = True
        models["anthropic"]["roles"] = [orch.DEV]
        roles = orch.role_limits(models)
        self.assertEqual(roles[orch.DEV], {"max_chars": 1, "chain": ["claude-opus-5-5", "free"]})
        self.assertNotIn("chain", roles[orch.QA])
        self.assertNotIn("chain", models["roles"][orch.DEV])  # la configurazione non viene toccata


if __name__ == "__main__":
    unittest.main()
