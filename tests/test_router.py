"""Test per il router economico (tools.router)."""

import unittest
from unittest import mock

from tools.router import classify, choose_chain, _classify_with_model


class RouterFastRulesTest(unittest.TestCase):
    """Test delle regole veloci di classificazione (senza chiamare modelli)."""

    def test_empty_task_is_simple(self):
        self.assertEqual(classify(""), "semplice")
        self.assertEqual(classify(None), "semplice")  # type: ignore[arg-type]

    def test_long_task_is_complex(self):
        long_task = "x" * 600
        self.assertEqual(classify(long_task), "complesso")

    def test_medium_task_without_keywords_is_complex(self):
        medium_task = "x" * 300
        self.assertEqual(classify(medium_task), "complesso")

    def test_complex_keywords(self):
        for kw in ["architettura", "refactoring", "migrazione", "sicurezza", "progetta",
                   "più file", "sistema", "design", "pianifica", "database", "api"]:
            task = f"Devo fare {kw} del progetto"
            self.assertEqual(classify(task), "complesso", f"keyword: {kw}")

    def test_simple_keywords_override(self):
        # Parole chiave semplici vincono se non c'era match complesso
        for kw in ["correggi", "rinomina", "testo", "colore", "typo", "fix", "rename",
                   "css", "stile", "margin", "padding", "font", "sposta", "nascondi"]:
            task = f"Devo {kw} il titolo"
            self.assertEqual(classify(task), "semplice", f"keyword: {kw}")

    def test_complex_keyword_beats_simple(self):
        # Se c'è una keyword complessa, vince anche se c'è una semplice
        task = "Refactoring del css e rinomina variabili"
        self.assertEqual(classify(task), "complesso")

    def test_case_insensitive(self):
        self.assertEqual(classify("ARCHITETTURA nuova"), "complesso")
        self.assertEqual(classify("Correggi typo"), "semplice")


class RouterModelFallbackTest(unittest.TestCase):
    """Test del fallback al modello quando le regole non bastano."""

    @mock.patch("tools.router.call_free_model")
    def test_model_returns_semplice(self, mock_call):
        mock_call.return_value = "semplice"
        result = classify("Task ambiguo senza keyword chiare", config={})
        self.assertEqual(result, "semplice")
        mock_call.assert_called_once()

    @mock.patch("tools.router.call_free_model")
    def test_model_returns_complesso(self, mock_call):
        mock_call.return_value = "complesso"
        result = classify("Task ambiguo senza keyword chiare", config={})
        self.assertEqual(result, "complesso")

    @mock.patch("tools.router.call_free_model")
    def test_model_returns_unexpected_falls_back_to_semplice(self, mock_call):
        mock_call.return_value = "forse"
        result = classify("Task ambiguo", config={})
        self.assertEqual(result, "semplice")

    @mock.patch("tools.router.call_free_model")
    def test_model_raises_exception_falls_back_to_semplice(self, mock_call):
        mock_call.side_effect = RuntimeError("modello giù")
        result = classify("Task ambiguo", config={})
        self.assertEqual(result, "semplice")

    @mock.patch("tools.router.call_free_model")
    def test_model_uses_chain_from_config(self, mock_call):
        mock_call.return_value = "semplice"
        config = {
            "models": {
                "router": {
                    "chain": ["custom-model-1", "custom-model-2"]
                }
            }
        }
        classify("Task ambiguo", config=config)
        # Verifica che la catena passata a call_free_model sia quella dal config
        args, kwargs = mock_call.call_args
        self.assertEqual(kwargs.get("chain"), ["custom-model-1", "custom-model-2"])

    @mock.patch("tools.router.call_free_model")
    def test_model_uses_default_chain_when_no_config(self, mock_call):
        mock_call.return_value = "semplice"
        classify("Task ambiguo", config=None)
        args, kwargs = mock_call.call_args
        self.assertEqual(kwargs.get("chain"), ["nemotron-3.5-lightning", "gemini-flash"])

    @mock.patch("tools.router.call_free_model")
    def test_model_uses_default_chain_when_config_missing_router(self, mock_call):
        mock_call.return_value = "semplice"
        config = {"models": {}}  # nessun router
        classify("Task ambiguo", config=config)
        args, kwargs = mock_call.call_args
        self.assertEqual(kwargs.get("chain"), ["nemotron-3.5-lightning", "gemini-flash"])


class RouterChooseChainTest(unittest.TestCase):
    """Test di choose_chain con varie configurazioni."""

    def test_no_router_config_returns_role_chain(self):
        config = {
            "models": {"chain": ["default-model"]},
            "roles": {"developer": {"chain": ["dev-model"]}}
        }
        chain = choose_chain("developer", "qualsiasi task", config)
        self.assertEqual(chain, ["dev-model"])

    def test_no_router_config_falls_back_to_models_chain(self):
        config = {
            "models": {"chain": ["default-model"]},
            "roles": {}
        }
        chain = choose_chain("ruolo_inesistente", "qualsiasi task", config)
        self.assertEqual(chain, ["default-model"])

    def test_router_config_without_cheap_chain_returns_role_chain(self):
        config = {
            "models": {
                "chain": ["default-model"],
                "router": {"chain": ["router-model"]}  # manca cheap_chain
            },
            "roles": {"developer": {"chain": ["dev-model"]}}
        }
        chain = choose_chain("developer", "qualsiasi task", config)
        self.assertEqual(chain, ["dev-model"])

    def test_simple_task_uses_cheap_chain(self):
        config = {
            "models": {
                "chain": ["default-model"],
                "router": {
                    "chain": ["router-model"],
                    "cheap_chain": ["cheap-model-1", "cheap-model-2"]
                }
            },
            "roles": {"developer": {"chain": ["dev-model"]}}
        }
        # Task con keyword semplice
        chain = choose_chain("developer", "correggi typo nel titolo", config)
        self.assertEqual(chain, ["cheap-model-1", "cheap-model-2"])

    def test_complex_task_uses_normal_chain(self):
        config = {
            "models": {
                "chain": ["default-model"],
                "router": {
                    "chain": ["router-model"],
                    "cheap_chain": ["cheap-model-1", "cheap-model-2"]
                }
            },
            "roles": {"developer": {"chain": ["dev-model"]}}
        }
        # Task con keyword complessa
        chain = choose_chain("developer", "refactoring architettura database", config)
        self.assertEqual(chain, ["dev-model"])

    def test_simple_task_without_role_chain_falls_back_to_models_chain(self):
        config = {
            "models": {
                "chain": ["default-model"],
                "router": {
                    "chain": ["router-model"],
                    "cheap_chain": ["cheap-model-1", "cheap-model-2"]
                }
            },
            "roles": {}
        }
        chain = choose_chain("ruolo_inesistente", "correggi typo", config)
        self.assertEqual(chain, ["cheap-model-1", "cheap-model-2"])

    def test_complex_task_without_role_chain_falls_back_to_models_chain(self):
        config = {
            "models": {
                "chain": ["default-model"],
                "router": {
                    "chain": ["router-model"],
                    "cheap_chain": ["cheap-model-1", "cheap-model-2"]
                }
            },
            "roles": {}
        }
        chain = choose_chain("ruolo_inesistente", "refactoring completo", config)
        self.assertEqual(chain, ["default-model"])


class RouterMissingConfigTest(unittest.TestCase):
    """Test comportamento quando models.router è assente."""

    def test_classify_with_none_config(self):
        # Non deve sollevare eccezioni
        result = classify("correggi typo", config=None)
        self.assertEqual(result, "semplice")

    def test_classify_with_empty_config(self):
        result = classify("correggi typo", config={})
        self.assertEqual(result, "semplice")

    def test_classify_with_models_but_no_router(self):
        config = {"models": {"chain": ["model"]}}
        result = classify("correggi typo", config=config)
        self.assertEqual(result, "semplice")

    def test_choose_chain_with_none_config_raises(self):
        # choose_chain richiede config, ma se models.router manca usa role chain
        config = {
            "models": {"chain": ["default"]},
            "roles": {"dev": {"chain": ["role-chain"]}}
        }
        chain = choose_chain("dev", "task", config)
        self.assertEqual(chain, ["role-chain"])

    def test_choose_chain_with_empty_models(self):
        config = {"models": {}, "roles": {"dev": {"chain": ["role-chain"]}}}
        chain = choose_chain("dev", "task", config)
        self.assertEqual(chain, ["role-chain"])


if __name__ == "__main__":
    unittest.main()
