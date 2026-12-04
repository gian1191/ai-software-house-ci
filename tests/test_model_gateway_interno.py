"""Prove delle parti interne di model_gateway: pause, errori, consumi, fornitori. Nessuna rete."""
import json
import subprocess
import sys
import tempfile
import time
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import model_gateway as mg


class Errore(Exception):
    def __init__(self, testo="", status_code=None, body=None):
        super().__init__(testo)
        self.status_code = status_code
        self.body = body


class Isolato(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        radice = Path(self.tmp.name)
        for nome, valore in (("COOLDOWN_FILE", radice / "runs" / "c.json"), ("PROVIDERS_FILE", radice / "runs" / "p.json"),
                             ("_cooldown_until", {}), ("_rate_strikes", {}), ("_model_provider", {}),
                             ("_status_read_at", 0.0), ("USAGE_HOOK", None),
                             ("USAGE", {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "by_model": {}})):
            patcher = mock.patch.object(mg, nome, valore)
            patcher.start()
            self.addCleanup(patcher.stop)


class PauseTest(Isolato):
    def test_salva_e_ricarica_solo_le_pause_future(self):
        mg._cooldown_until.update({"a": time.time() + 100, "b": time.time() - 100})
        mg._save_cooldowns()
        self.assertEqual(list(json.loads(mg.COOLDOWN_FILE.read_text())), ["a"])
        mg._cooldown_until.clear()
        mg._load_cooldowns()
        self.assertEqual(list(mg._cooldown_until), ["a"])

    def test_file_rotto_o_mancante(self):
        mg._load_cooldowns()
        mg.COOLDOWN_FILE.parent.mkdir(parents=True)
        mg.COOLDOWN_FILE.write_text("non json")
        mg._load_cooldowns()
        self.assertEqual(mg._cooldown_until, {})
        mg.COOLDOWN_FILE.write_text(json.dumps({"x": "no", "y": time.time() + 50}))
        mg._load_cooldowns()
        self.assertEqual(list(mg._cooldown_until), ["y"])

    def test_salvataggio_impossibile_non_ferma(self):
        with mock.patch.object(Path, "mkdir", side_effect=OSError("no")):
            mg._save_cooldowns()

    def test_clear_per_prefisso(self):
        mg._cooldown_until.update({"claude-a": 1, "altro": 2})
        mg.clear_cooldowns("claude")
        self.assertEqual(list(mg._cooldown_until), ["altro"])

    def test_chiavi_condivise_e_pause_crescenti(self):
        self.assertEqual(mg._key_of("gemini-flash"), "gemini")
        self.assertEqual(mg._key_of("altro"), "altro")
        chain = ["gemini-flash", "gemini-3.8-flash", "altro"]
        pause = [mg._rate_limited("gemini-flash", chain) for _ in range(4)]
        self.assertEqual(pause, [60, 600, 3600, 3600])
        self.assertIn("gemini-3.8-flash", mg._cooldown_until)
        self.assertNotIn("altro", mg._cooldown_until)


class ErroriTest(unittest.TestCase):
    def test_tool_id(self):
        self.assertEqual(mg._tool_id("a.b:c"), "a_b_c")
        self.assertEqual(mg._tool_id(""), "call")

    def test_si_passa_al_successivo(self):
        self.assertTrue(mg._should_fall_back(OSError("x")))
        self.assertTrue(mg._should_fall_back(subprocess.TimeoutExpired("c", 1)))
        self.assertTrue(mg._should_fall_back(RuntimeError("Claude Code lento")))
        self.assertFalse(mg._should_fall_back(RuntimeError("altro")))
        esterno = type("E", (Exception,), {"__module__": "anthropic.errors"})
        self.assertTrue(mg._should_fall_back(esterno()))
        self.assertFalse(mg._should_fall_back(ValueError("x")))

    def test_errori_di_stato(self):
        richiesta = mock.MagicMock()
        for stato, atteso in ((500, True), (404, True), (413, True), (401, False)):
            err = mg.APIStatusError("m", response=mock.MagicMock(status_code=stato, request=richiesta), body=None)
            self.assertEqual(mg._should_fall_back(err), atteso, stato)
        self.assertTrue(mg._should_fall_back(mg.APITimeoutError(request=richiesta)))
        self.assertTrue(mg._should_fall_back(mg.APIConnectionError(request=richiesta)))

    def test_claude_non_disponibile(self):
        with mock.patch.object(mg, "is_claude_code", return_value=True):
            self.assertTrue(mg._claude_unavailable("m", Errore()))
        with mock.patch.object(mg, "is_claude_code", return_value=False), mock.patch.object(mg, "is_claude", return_value=True):
            self.assertTrue(mg._claude_unavailable("m", Errore(status_code=401)))
            self.assertFalse(mg._claude_unavailable("m", Errore(status_code=500)))
        with mock.patch.object(mg, "is_claude_code", return_value=False), mock.patch.object(mg, "is_claude", return_value=False):
            self.assertFalse(mg._claude_unavailable("m", Errore(status_code=401)))

    def test_fornitore_che_rifiuta_e_modello_sparito(self):
        self.assertTrue(mg._provider_rejects(Errore("provider_bad_request", 400)))
        self.assertFalse(mg._provider_rejects(Errore("provider_bad_request, Too Large", 400)))
        self.assertFalse(mg._provider_rejects(Errore("x", 500)))
        self.assertTrue(mg._model_missing(Errore(status_code=404)))
        self.assertFalse(mg._model_missing(Errore(status_code=500)))

    def test_dettaglio_errore(self):
        self.assertEqual(mg._error_detail(Errore("x", body={"error": {"message": "dentro"}})), "dentro")
        self.assertEqual(mg._error_detail(Errore("x", body={"error": "piatto"})), "piatto")
        self.assertEqual(mg._error_detail(Errore("solo testo")), "solo testo")
        self.assertEqual(len(mg._error_detail(Errore("y" * 500))), 300)


class ConsumiTest(Isolato):
    def test_registra_e_riassume(self):
        mg._record_usage("m1", R(prompt_tokens=10, completion_tokens=5))
        mg._record_usage("m1", R(prompt_tokens=None, completion_tokens=None))
        self.assertEqual(mg.USAGE["by_model"]["m1"], {"calls": 2, "prompt_tokens": 10, "completion_tokens": 5})
        with mock.patch.object(mg, "claude_cost", return_value=0.5):
            testo = mg.usage_summary()
        self.assertIn("2 chiamate ai modelli, 10 token in ingresso e 5 in uscita", testo)
        self.assertIn("m1: 2 chiamate", testo)
        self.assertIn("0.50$", testo)

    def test_hook_ogni_dieci_chiamate_e_hook_rotto(self):
        visti = []
        mg.USAGE_HOOK = visti.append
        for _ in range(10):
            mg._record_usage("m", R(prompt_tokens=1, completion_tokens=1))
        self.assertEqual(len(visti), 1)
        mg.USAGE_HOOK = mock.Mock(side_effect=RuntimeError("no"))
        for _ in range(10):
            mg._record_usage("m", R(prompt_tokens=1, completion_tokens=1))


class ClientTest(unittest.TestCase):
    def test_client_gratuito(self):
        with mock.patch.object(mg, "_client", None), mock.patch.dict(mg.os.environ, {"FREELLMAPI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                mg._get_client()
        with mock.patch.object(mg, "_client", None), mock.patch.dict(mg.os.environ, {"FREELLMAPI_API_KEY": "k"}), \
                mock.patch.object(mg, "OpenAI") as apri:
            primo = mg._get_client()
            self.assertEqual(apri.call_args.kwargs["max_retries"], 0)
        with mock.patch.object(mg, "_client", primo):
            self.assertIs(mg._get_client(), primo)

    def test_client_claude(self):
        finto = types.SimpleNamespace(Anthropic=mock.MagicMock())
        with mock.patch.object(mg, "_claude_client", None), mock.patch.dict(sys.modules, {"anthropic": finto}), \
                mock.patch.dict(mg.ANTHROPIC, {"timeout": 30}):
            mg._get_claude_client()
        finto.Anthropic.assert_called_once()
        with mock.patch.object(mg, "_claude_client", "gia"):
            self.assertEqual(mg._get_claude_client(), "gia")


class FornitoriTest(Isolato):
    def test_ricorda_il_fornitore_e_lo_salva(self):
        mg._remember_provider("m1", "groq/llama")
        self.assertEqual(json.loads(mg.PROVIDERS_FILE.read_text()), {"m1": "groq"})
        mg._remember_provider("m1", "groq/altro")  # invariato
        mg._remember_provider("m2", None)  # niente da ricordare
        self.assertEqual(mg._model_provider, {"m1": "groq"})

    def test_carica_i_fornitori_noti_prima_di_salvare(self):
        mg.PROVIDERS_FILE.parent.mkdir(parents=True)
        mg.PROVIDERS_FILE.write_text(json.dumps({"vecchio": "cohere"}))
        mg._remember_provider("nuovo", "groq/x")
        self.assertEqual(json.loads(mg.PROVIDERS_FILE.read_text()), {"vecchio": "cohere", "nuovo": "groq"})

    def test_salvataggio_fornitori_impossibile(self):
        with mock.patch.object(Path, "mkdir", side_effect=OSError("no")):
            mg._remember_provider("m", "groq/x")
        mg.PROVIDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
        mg.PROVIDERS_FILE.write_text("rotto")
        mg._model_provider.clear()
        mg._load_providers()

    def stato(self, providers):
        risposta = mock.MagicMock()
        risposta.__enter__.return_value.read.return_value = json.dumps({"providers": providers}).encode()
        return mock.patch.object(mg.urllib.request, "urlopen", return_value=risposta)

    def test_spento_o_troppo_presto(self):
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "0"}):
            self.assertEqual(mg.refresh_provider_status(), [])
        mg._status_read_at = time.time()
        self.assertEqual(mg.refresh_provider_status(), [])

    def test_fornitore_esaurito_mette_in_pausa_i_suoi_modelli(self):
        mg._model_provider.update({"mio-groq": "groq", "altro": "cohere"})
        ripresa = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}), self.stato([{"platform": "groq", "status": "rate_limited", "resume_at": ripresa},
                         {"platform": "cohere", "status": "ok"},
                         {"platform": "x", "status": "rate_limited", "resume_at": "non una data"},
                         {"platform": "y", "status": "rate_limited"}]):
            messi = mg.refresh_provider_status(force=True)
        self.assertEqual(messi, ["mio-groq"])
        self.assertIn("mio-groq", mg._cooldown_until)
        self.assertTrue(mg.COOLDOWN_FILE.exists())

    def test_rete_giu(self):
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}), \
                mock.patch.object(mg.urllib.request, "urlopen", side_effect=OSError("giù")):
            self.assertEqual(mg.refresh_provider_status(force=True), [])


class GiriTest(Isolato):
    def test_ritenta_dopo_un_fallimento_totale(self):
        esiti = [mg.AllModelsFailed("tutti giù"), "risposta"]
        def una(*_a, **_k):
            esito = esiti.pop(0)
            if isinstance(esito, Exception):
                raise esito
            return esito
        with mock.patch.object(mg, "CASCADE_RETRY_DELAYS", [5]), mock.patch.object(mg, "_complete_once", side_effect=una), \
                mock.patch.object(mg, "refresh_provider_status") as stato, mock.patch.object(mg.time, "sleep") as dormi, \
                mock.patch.object(mg, "_notify_office") as ufficio:
            self.assertEqual(mg._complete([], ["m"]), "risposta")
        dormi.assert_called_once_with(5)
        ufficio.assert_called_once()
        self.assertEqual(stato.call_count, 2)

    def test_senza_ripetizioni_o_troppo_grande_solleva(self):
        with mock.patch.object(mg, "CASCADE_RETRY_DELAYS", [5]), mock.patch.object(mg, "refresh_provider_status"), \
                mock.patch.object(mg, "_complete_once", side_effect=mg.AllModelsFailed("tutti giù")):
            with self.assertRaises(mg.AllModelsFailed):
                mg._complete([], ["m"], retries=False)
        with mock.patch.object(mg, "CASCADE_RETRY_DELAYS", [5]), mock.patch.object(mg, "refresh_provider_status"), \
                mock.patch.object(mg, "_only_too_large", return_value=True), \
                mock.patch.object(mg, "_complete_once", side_effect=mg.AllModelsFailed("troppo grande")):
            with self.assertRaises(mg.AllModelsFailed):
                mg._complete([], ["m"])

    def test_con_claude_in_cascata_non_legge_lo_stato(self):
        with mock.patch.object(mg, "is_claude", return_value=True), mock.patch.object(mg, "refresh_provider_status") as stato, \
                mock.patch.object(mg, "_complete_once", return_value="ok"):
            self.assertEqual(mg._complete([], ["claude"]), "ok")
        stato.assert_not_called()


if __name__ == "__main__":
    unittest.main()
