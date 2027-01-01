"""model_gateway: configurazione, chiamate a Claude (API e CLI) e rami della cascata, tutto con finti."""
import base64
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import model_gateway as mg
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: F401
from tests.test_model_gateway_interno import Errore, Isolato


class ConfigurazioneTest(unittest.TestCase):
    def test_configure_sostituisce_catene_e_impostazioni(self):
        catena, visione = list(mg.MODEL_CHAIN), list(mg.VISION_CHAIN)
        anthropic, codice = dict(mg.ANTHROPIC), dict(mg.CLAUDE_CODE)
        self.addCleanup(lambda: (mg.MODEL_CHAIN.__setitem__(slice(None), catena),
                                 mg.VISION_CHAIN.__setitem__(slice(None), visione),
                                 mg.ANTHROPIC.update(anthropic), mg.CLAUDE_CODE.update(codice)))
        mg.configure(chain=["a"], vision_chain=["v"], anthropic={"effort": "alto", "inventata": 1},
                     claude_code={"effort": "medio"})
        self.assertEqual((mg.MODEL_CHAIN, mg.VISION_CHAIN), (["a"], ["v"]))
        self.assertEqual(mg.ANTHROPIC["effort"], "alto")
        self.assertNotIn("inventata", mg.ANTHROPIC)
        self.assertEqual(mg.CLAUDE_CODE["effort"], "medio")

    def test_comando_del_cli_cercato_nell_app_desktop(self):
        with mock.patch.object(mg.shutil, "which", return_value=None), \
                mock.patch.dict(mg.CLAUDE_CODE, {"command": "claude"}), tempfile.TemporaryDirectory() as t:
            eseguibile = Path(t) / "Library/Application Support/Claude/claude-code/1.0/x/claude.app/Contents/MacOS/claude"
            eseguibile.parent.mkdir(parents=True)
            eseguibile.write_text("#!/bin/sh\n")
            eseguibile.chmod(0o755)
            with mock.patch.object(mg.Path, "home", return_value=Path(t)):
                self.assertEqual(mg.claude_code_command(), str(eseguibile))
            with mock.patch.object(mg.Path, "home", return_value=Path(t) / "vuoto"):
                self.assertIsNone(mg.claude_code_command())

    def test_notifica_ufficio_con_errore_non_ferma(self):
        ufficio = mock.Mock()
        ufficio.llm_call.side_effect = RuntimeError("giù")
        with mock.patch.object(mg, "visual_office", ufficio):
            mg._notify_office(model="m")
        ufficio.llm_call.assert_called_once()


def risposta_claude(blocchi, stop="end_turn"):
    uso = R(input_tokens=10, output_tokens=5, cache_read_input_tokens=2, cache_creation_input_tokens=1)
    return R(content=blocchi, stop_reason=stop, usage=uso)


class ClaudeApiTest(unittest.TestCase):
    def test_contenuti_multimodali(self):
        blocchi = mg._claude_content([{"type": "text", "text": "  "}, {"type": "text", "text": "ciao"},
                                      {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}},
                                      {"type": "image_url", "image_url": {"url": "http://x/y.png"}}, {"type": "altro"}])
        self.assertEqual([b["type"] for b in blocchi], ["text", "image", "image"])
        self.assertEqual(blocchi[1]["source"], {"type": "base64", "media_type": "image/png", "data": "QUJD"})
        self.assertEqual(blocchi[2]["source"]["type"], "url")
        self.assertEqual(mg._claude_content("   "), [])
        self.assertEqual(mg._claude_content(None), [])

    def test_richiesta_con_tool_e_argomenti_rotti(self):
        payload = [{"role": "system", "content": "sei bravo"}, {"role": "user", "content": "fai"},
                   {"role": "assistant", "content": "", "tool_calls": [
                       {"id": "c 1", "function": {"name": "f", "arguments": "{non json"}}]},
                   {"role": "tool", "tool_call_id": "c 1", "content": "fatto"}]
        tools = [{"function": {"name": "f"}}]
        r = mg.to_claude_request(payload, tools)
        self.assertEqual(r["system"], "sei bravo")
        self.assertEqual(r["tools"][0]["input_schema"], {"type": "object", "properties": {}})
        usi = [b for m in r["messages"] for b in m["content"] if b["type"] == "tool_use"]
        self.assertEqual(usi[0]["input"], {})
        self.assertNotIn("tools", mg.to_claude_request(payload))

    def test_chiamata_con_effort_testo_e_tool(self):
        blocco_testo = R(type="text", text="ecco")
        blocco_tool = R(type="tool_use", id="t1", name="f", input={"a": 1})
        client = mock.Mock()
        client.messages.create.return_value = risposta_claude([blocco_testo, blocco_tool])
        with mock.patch.object(mg, "_get_claude_client", return_value=client), \
                mock.patch.dict(mg.ANTHROPIC, {"effort": "alto"}):
            messaggio, uso = mg._call_claude("claude-x", [{"role": "user", "content": "fai"}], max_tokens=10)
        self.assertEqual(client.messages.create.call_args.kwargs["output_config"], {"effort": "alto"})
        self.assertEqual(client.messages.create.call_args.kwargs["max_tokens"], 16000)
        self.assertEqual(messaggio.content, "ecco")
        self.assertEqual(messaggio.tool_calls[0].model_dump()["function"]["name"], "f")
        self.assertEqual((uso.prompt_tokens, uso.completion_tokens), (13, 5))

    def test_rifiuto_di_claude(self):
        client = mock.Mock()
        client.messages.create.return_value = risposta_claude([], stop="refusal")
        with mock.patch.object(mg, "_get_claude_client", return_value=client), mock.patch.dict(mg.ANTHROPIC, {"effort": ""}):
            with self.assertRaises(ValueError):
                mg._call_claude("claude-x", [{"role": "user", "content": "fai"}])


class ClaudeCodeTest(unittest.TestCase):
    def chiama(self, stdout, codice=0, stderr="", **kw):
        fatto = subprocess.CompletedProcess([], codice, stdout, stderr)
        with mock.patch.object(mg, "claude_code_command", return_value="/bin/claude"), \
                mock.patch.object(mg.subprocess, "run", return_value=fatto) as run, \
                mock.patch.dict(mg.CLAUDE_CODE, {"effort": kw.pop("effort", ""), "timeout": 30}):
            risultato = mg._call_claude_code("claude-code/sonnet", [{"role": "system", "content": "S"},
                                                                   {"role": "user", "content": "domanda"}])
        return risultato, run

    def test_risposta_riuscita_con_sistema_ed_effort(self):
        (messaggio, uso), run = self.chiama(json.dumps({"result": "ok", "usage": {"input_tokens": 4, "output_tokens": 2,
                                                                                   "cache_read_input_tokens": 1}}),
                                            effort="alto")
        comando = run.call_args.args[0]
        self.assertIn("--system-prompt", comando)
        self.assertIn("--effort", comando)
        self.assertEqual((messaggio.content, uso.prompt_tokens, uso.completion_tokens), ("ok", 5, 2))

    def test_non_json(self):
        with self.assertRaises(RuntimeError) as c:
            self.chiama("boh", codice=1, stderr="errore")
        self.assertIn("non ha risposto", str(c.exception))

    def test_limite_dell_abbonamento_e_errore_generico(self):
        with self.assertRaises(mg.UsageLimitReached):
            self.chiama(json.dumps({"is_error": True, "result": "Usage limit reached"}))
        with self.assertRaises(RuntimeError):
            self.chiama(json.dumps({"is_error": True, "result": "", "subtype": "boom"}))

    def test_compattazione_del_contesto(self):
        self.assertEqual(mg._shorten("abc", 10), "abc")
        self.assertIn("caratteri omessi", mg._shorten("x" * 100, 10))
        self.assertEqual(mg._compact_context(None), "")
        self.assertIn('"a":1', mg._compact_context({"a": 1}))


class CascataTest(Isolato):
    def test_giro_unico_senza_pause_e_modello_claude_non_pronto(self):
        with mock.patch.object(mg, "claude_ready", return_value="finito"):
            with self.assertRaises(mg.AllModelsFailed):
                with mock.patch.object(mg, "_usable", return_value=["claude-x"]), \
                        mock.patch.object(mg, "_notify_office"):
                    mg._complete_once([{"role": "user", "content": "x"}], ["claude-x"])

    def msg(self, testo="ciao", tool=None):
        return R(content=testo, tool_calls=tool)

    def prova(self, modello, effetto, **kw):
        with mock.patch.object(mg, "_usable", return_value=[modello]), mock.patch.object(mg, "_notify_office"), \
                mock.patch.object(mg, "claude_ready", return_value=None), \
                mock.patch.object(mg, "_call_claude", side_effect=effetto), \
                mock.patch.object(mg, "_call_claude_code", side_effect=effetto), \
                mock.patch.object(mg, "_save_cooldowns"), mock.patch.object(mg, "PAUSA_RUNS", Path(self.tmp.name)):
            return mg._complete_once([{"role": "user", "content": "x"}], [modello], **kw)

    def test_claude_e_claude_code_rispondono(self):
        uso = R(prompt_tokens=1, completion_tokens=1)
        self.assertEqual(self.prova("claude-x", [(self.msg(), uso)]).content, "ciao")
        self.assertEqual(self.prova("claude-code/x", [(self.msg(), uso)]).content, "ciao")

    def test_risposta_vuota_e_spazzatura_passano_oltre(self):
        uso = R(prompt_tokens=1, completion_tokens=1)
        with self.assertRaises(mg.AllModelsFailed) as c:
            self.prova("claude-x", [(self.msg("  "), uso)])
        self.assertIn("risposta vuota", str(c.exception))
        with mock.patch.object(mg, "e_spazzatura", return_value=True), self.assertRaises(mg.AllModelsFailed) as c:
            self.prova("claude-x", [(self.msg("lettere"), uso)])
        self.assertIn("senza senso", str(c.exception))

    def test_limite_dell_abbonamento_scrive_la_pausa(self):
        with mock.patch("tools.limite_claude.segna_limite") as segna, self.assertRaises(mg.AllModelsFailed) as c:
            self.prova("claude-code/x", mg.UsageLimitReached("limit"))
        self.assertIn("limiti dell'abbonamento", str(c.exception))
        segna.assert_called_once()

    def test_limite_con_file_di_pausa_non_scrivibile(self):
        with mock.patch("tools.limite_claude.segna_limite", side_effect=OSError("no")), \
                self.assertRaises(mg.AllModelsFailed):
            self.prova("claude-code/x", mg.UsageLimitReached("limit"))

    def test_errore_che_non_si_aggira_si_propaga(self):
        with mock.patch.object(mg, "_should_fall_back", return_value=False), self.assertRaises(KeyError):
            self.prova("claude-x", KeyError("x"))

    def test_modello_mancante_e_fornitore_che_rifiuta(self):
        with mock.patch.object(mg, "_should_fall_back", return_value=True), \
                mock.patch.object(mg, "_model_missing", return_value=True), \
                mock.patch.object(mg, "_provider_rejects", return_value=True), \
                mock.patch.object(mg, "_claude_unavailable", return_value=True), \
                self.assertRaises(mg.AllModelsFailed):
            self.prova("claude-x", Errore("404"))
        self.assertIn("claude-x", mg._cooldown_until)
        self.assertEqual(mg._model_missing_strikes.get("claude-x"), 1)

    def test_altro_errore_azzera_i_colpi_e_rate_limit_mette_in_pausa(self):
        mg._model_missing_strikes["claude-x"] = 3
        with mock.patch.object(mg, "_should_fall_back", return_value=True), self.assertRaises(mg.AllModelsFailed):
            self.prova("claude-x", Errore("boh"))
        self.assertNotIn("claude-x", mg._model_missing_strikes)
        with mock.patch.object(mg, "_rate_limited", return_value=5) as pausa, self.assertRaises(mg.AllModelsFailed):
            self.prova("claude-x", mg.RateLimitError("429", response=mock.Mock(status_code=429, headers={}), body=None))
        pausa.assert_called_once()

    def test_fornitore_ricordato_per_modelli_non_claude(self):
        raw = mock.Mock()
        raw.parse.return_value = R(choices=[R(message=self.msg())], usage=R(prompt_tokens=1, completion_tokens=1))
        raw.headers = {"x-routed-via": "google"}
        client = mock.Mock()
        client.chat.completions.with_raw_response.create.return_value = raw
        with mock.patch.object(mg, "_usable", return_value=["gemini"]), mock.patch.object(mg, "_notify_office"), \
                mock.patch.object(mg, "_get_client", return_value=client), \
                mock.patch.object(mg, "_remember_provider") as ricorda:
            mg._complete_once([{"role": "user", "content": "x"}], ["gemini"], max_tokens=mg.MAX_OUTPUT_TOKENS + 1)
        ricorda.assert_called_once_with("gemini", "google")
        self.assertIn("timeout", client.chat.completions.with_raw_response.create.call_args.kwargs)


class ChiamateTest(unittest.TestCase):
    def test_testo_con_router_e_senza(self):
        with mock.patch("tools.router.choose_chain", return_value=["m"]) as scelta, \
                mock.patch.object(mg, "_complete", return_value=R(content="testo", tool_calls=None)) as completa:
            self.assertEqual(mg.call_free_model([{"role": "user", "content": "x"}], role="dev", task="t", config={"a": 1}),
                             "testo")
        scelta.assert_called_once_with("dev", "t", {"a": 1})
        self.assertEqual(completa.call_args.args[1], ["m"])

    def test_con_tool_restituisce_il_messaggio_dell_assistente(self):
        chiamata = R(model_dump=lambda exclude_none=True: {"id": "1"})
        with mock.patch("tools.router.choose_chain", return_value=["m"]), \
                mock.patch.object(mg, "_complete", return_value=R(content=None, tool_calls=[chiamata])):
            r = mg.call_free_model_with_tools([{"role": "user", "content": "x"}], [{"function": {"name": "f"}}],
                                              role="dev", task="t", config={"a": 1})
        self.assertEqual(r, {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]})
        with mock.patch.object(mg, "_complete", return_value=R(content="ok", tool_calls=None)):
            self.assertEqual(mg.call_free_model_with_tools([{"role": "user", "content": "x"}], [])["content"], "ok")

    def test_visione(self):
        with tempfile.TemporaryDirectory() as t:
            png = Path(t) / "a.png"
            png.write_bytes(b"png")
            with mock.patch.object(mg, "_complete", return_value=R(content="vedo")) as completa:
                self.assertEqual(mg.call_vision_model("che c'è?", png), "vedo")
        url = completa.call_args.args[0][0]["content"][1]["image_url"]["url"]
        self.assertEqual(url, "data:image/png;base64," + base64.b64encode(b"png").decode())
        self.assertIn("timeout", completa.call_args.kwargs)


class RiduzioneTest(unittest.TestCase):
    def test_il_contesto_del_progetto_diventa_un_messaggio_di_sistema(self):
        ridotto = mg.trim_messages([{"role": "user", "content": "ciao"}], {"progetto": "x"})
        self.assertTrue(any(m["role"] == "system" and "Contesto del progetto" in m["content"] for m in ridotto))


if __name__ == "__main__":
    unittest.main()
