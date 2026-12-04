import unittest
from types import SimpleNamespace
import model_gateway


class TestUsageHook(unittest.TestCase):
    def test_usage_hook_called_every_10_calls(self):
        # Setup: hook che registra le chiamate
        hook_calls = []

        def hook(summary: str):
            hook_calls.append(summary)

        # Imposta l'hook e azzera USAGE
        model_gateway.USAGE_HOOK = hook
        model_gateway.USAGE["calls"] = 0
        model_gateway.USAGE["prompt_tokens"] = 0
        model_gateway.USAGE["completion_tokens"] = 0
        model_gateway.USAGE["by_model"] = {}

        # Crea un oggetto usage semplice
        usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1)

        # Chiama _record_usage 10 volte
        for _ in range(10):
            model_gateway._record_usage("test-model", usage)

        # Verifica che l'hook sia stato chiamato esattamente una volta
        self.assertEqual(len(hook_calls), 1, f"Hook chiamato {len(hook_calls)} volte, atteso 1")

        # Cleanup: rimetti USAGE_HOOK a None e azzera USAGE
        model_gateway.USAGE_HOOK = None
        model_gateway.USAGE["calls"] = 0
        model_gateway.USAGE["prompt_tokens"] = 0
        model_gateway.USAGE["completion_tokens"] = 0
        model_gateway.USAGE["by_model"] = {}



class TestUsageHookCollegato(unittest.TestCase):
    def test_orchestrator_imposta_l_hook(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text()
        self.assertIn("model_gateway.USAGE_HOOK = ", text)


if __name__ == "__main__":
    unittest.main()
