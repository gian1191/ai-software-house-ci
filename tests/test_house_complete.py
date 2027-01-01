"""Chiamata ai modelli (complete): cascata, ripartenze e errori (spostati da test_house.py senza cambiarli)."""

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
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: E402,F401
from tests.test_house import FakeCompletions  # noqa: E402


class CompleteTest(unittest.TestCase):
    def setUp(self):
        self.saved = model_gateway._client
        model_gateway._cooldown_until.clear()

    def tearDown(self):
        model_gateway._client = self.saved

    def use(self, behaviour):
        fake = FakeCompletions(behaviour)
        model_gateway._client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(with_raw_response=fake)))
        return fake

    def test_falls_back_on_timeout_and_empty_answer(self):
        import httpx
        from openai import APITimeoutError
        fake = self.use({"a": APITimeoutError(request=httpx.Request("POST", "http://x")), "b": "  ", "c": "ok"})
        self.assertEqual(model_gateway._complete([], ["a", "b", "c"]).content, "ok")
        self.assertEqual(fake.calls, ["a", "b", "c"])

    def test_falls_back_when_request_too_large(self):
        import httpx
        from openai import APIStatusError
        response = httpx.Response(413, request=httpx.Request("POST", "http://x"))
        self.use({"a": APIStatusError("troppo grande", response=response, body=None), "b": "ok"})
        self.assertEqual(model_gateway._complete([], ["a", "b"]).content, "ok")

    def test_unexpected_error_is_raised(self):
        self.use({"a": KeyError("bug")})
        with self.assertRaises(KeyError):
            model_gateway._complete([], ["a", "b"])

    def test_all_failed(self):
        self.use({"a": "", "b": ""})
        with self.assertRaises(model_gateway.AllModelsFailed):
            model_gateway._complete([], ["a", "b"])

    def test_retries_the_whole_cascade_after_waiting(self):
        import httpx
        from openai import APITimeoutError
        timeout = APITimeoutError(request=httpx.Request("POST", "http://x"))
        answers = iter([timeout, timeout, "ok"])

        class Flaky(FakeCompletions):
            def create(self, model, messages, **kwargs):
                self.behaviour[model] = next(answers)
                return super().create(model, messages, **kwargs)

        fake = Flaky({})
        model_gateway._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            with_raw_response=fake)))
        with mock.patch.object(model_gateway, "CASCADE_RETRY_DELAYS", [5, 10]), \
                mock.patch.object(model_gateway.time, "sleep") as sleep:
            self.assertEqual(model_gateway._complete([], ["a", "b"]).content, "ok")
        sleep.assert_called_once_with(5)
        self.assertEqual(fake.calls, ["a", "b", "a"])

    def test_optional_calls_do_a_single_round(self):
        self.use({"a": ""})
        with mock.patch.object(model_gateway, "CASCADE_RETRY_DELAYS", [1, 2]), \
                mock.patch.object(model_gateway.time, "sleep") as sleep:
            with self.assertRaises(model_gateway.AllModelsFailed):
                model_gateway._complete([], ["a"], retries=False)
        sleep.assert_not_called()

    def test_gives_up_after_the_last_round(self):
        self.use({"a": "", "b": ""})
        with mock.patch.object(model_gateway, "CASCADE_RETRY_DELAYS", [1, 2]), \
                mock.patch.object(model_gateway.time, "sleep") as sleep:
            with self.assertRaises(model_gateway.AllModelsFailed):
                model_gateway._complete([], ["a", "b"])
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2])

    def test_no_waiting_when_the_request_is_too_large_for_everyone(self):
        import httpx
        from openai import APIStatusError
        too_large = APIStatusError("troppo grande", response=httpx.Response(
            413, request=httpx.Request("POST", "http://x")), body=None)
        self.use({"a": too_large, "b": too_large})
        with mock.patch.object(model_gateway, "CASCADE_RETRY_DELAYS", [1]), \
                mock.patch.object(model_gateway.time, "sleep") as sleep:
            with self.assertRaises(model_gateway.AllModelsFailed):
                model_gateway._complete([], ["a", "b"])
        sleep.assert_not_called()

    def test_google_rate_limit_pauses_every_gemini_and_grows(self):
        import httpx
        from openai import RateLimitError
        limited = RateLimitError("429", response=httpx.Response(429, request=httpx.Request("POST", "http://x")),
                                 body=None)
        model_gateway._rate_strikes.clear()
        chain = ["gemini-3.8-flash", "gemini-flash", "nemotron"]
        with mock.patch.object(model_gateway, "_save_cooldowns"):
            self.use({"gemini-3.8-flash": limited, "nemotron": "ok"})
            start = model_gateway.time.time()
            model_gateway._complete([], chain)
            first = model_gateway._cooldown_until["gemini-flash"] - start
            self.assertAlmostEqual(first, model_gateway.RATE_LIMIT_STEPS[0], delta=5)
            self.assertNotIn("nemotron", model_gateway._cooldown_until)
            model_gateway._cooldown_until.clear()
            model_gateway._complete([], chain)
            second = model_gateway._cooldown_until["gemini-3.8-flash"] - model_gateway.time.time()
            self.assertGreater(second, first)
        model_gateway._rate_strikes.clear()

    def test_long_answers_get_a_longer_timeout(self):
        fake = self.use({"a": "ok"})
        seen = {}
        original = fake.create

        def spy(model, messages, **kwargs):
            seen.update(kwargs)
            return original(model, messages, **kwargs)

        fake.create = spy
        model_gateway._complete([], ["a"], max_tokens=6000)
        self.assertGreaterEqual(seen["timeout"], 150)  # Nemotron: circa 100 secondi per 6000 token
        self.assertEqual(model_gateway.output_timeout(500), float(os.getenv("GATEWAY_TIMEOUT", "60")))

    def test_configure_replaces_chain_in_place(self):
        saved = list(model_gateway.MODEL_CHAIN)
        alias = model_gateway.MODEL_CHAIN
        try:
            model_gateway.configure(["m1"])
            self.assertEqual(alias, ["m1"])
        finally:
            model_gateway.MODEL_CHAIN[:] = saved


if __name__ == "__main__":
    unittest.main()
