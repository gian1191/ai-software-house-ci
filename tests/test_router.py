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


def _testi_delle_prove(*nomi: str) -> list[str]:
    """Tutti i testi scritti nelle prove indicate (S13): servono per confrontare la ricerca nuova con quella vecchia."""
    import ast
    from pathlib import Path as _P
    testi: set[str] = set()
    for nome in nomi:
        albero = ast.parse((_P(__file__).parent / nome).read_text(encoding="utf-8"))
        testi |= {n.value for n in ast.walk(albero) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return sorted(testi)


_TESTI_FATTI_APPOSTA = ["a/" * 25000, "a." * 25000, "-" * 50000]


class PercorsiFileSenzaRitorniTest(unittest.TestCase):
    """S13: la ricerca dei nomi di file dà gli stessi risultati di prima, ma non rallenta sui testi fatti apposta."""

    VECCHIA = __import__("re").compile(
        r"(?<![\w/.-])(?:[\w.-]+/)*[\w-]+\.(?:py|js|css|html|json|md|sh|ya?ml|toml|txt|swift|plist)\b")
    CASI = ["tools/a.py, b.js e ./c.css", "a/b.py/c", "x.pyc tools/y.py.bak", "a//b.py", "-a/b-c.yml.", ".github/w.yaml",
            "../x.md", "dir.v2/sub/nome-file.toml!", "a.py-b.js", "ù/è.txt", "a/b/", "file.PY", "a.b/c.d/e.swift"]

    def test_stessi_risultati_della_ricerca_vecchia(self):
        from tools.router import percorsi_file
        testi = _testi_delle_prove("test_router.py", "test_router_ordine_semplice.py") + self.CASI
        for testo in testi:
            self.assertEqual(percorsi_file(testo), self.VECCHIA.findall(testo), testo[:80])

    def test_testi_fatti_apposta_in_meno_di_un_secondo(self):
        import time
        from tools.router import percorsi_file
        for testo in _TESTI_FATTI_APPOSTA + [t + "!.py" for t in _TESTI_FATTI_APPOSTA]:
            atteso = self.VECCHIA.findall(testo)
            inizio = time.perf_counter()
            trovati = percorsi_file(testo)
            self.assertLess(time.perf_counter() - inizio, 1.0)
            self.assertEqual(trovati, atteso)
            inizio = time.perf_counter()
            classify(testo)
            self.assertLess(time.perf_counter() - inizio, 1.0)


if __name__ == "__main__":
    unittest.main()
