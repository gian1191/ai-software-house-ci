"""O46: nessuna chiave esce dalla casa dentro un messaggio per un modello.

Le chiavi sono finte e si compongono a pezzi: nel sorgente non c'è mai una chiave intera.
Ogni strada di partenza ha la sua prova con un modello finto, che guarda che cosa è arrivato davvero.
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import model_gateway as mg
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: F401
from tools import visual_office

FINTA = "FINTA" + "x9Zk2" * 8
CHIAVE = "gh" + "p_" + FINTA[:36]
COPERTA = "ghp_…"
CORPO = "MIIE" + "abCD12+/" * 7
PRIVATA = "-----BEGIN RSA PRIVATE" + " KEY-----"
FINE = "-----END RSA PRIVATE" + " KEY-----"


def errore_occupato():
    return mg.RateLimitError("429", response=mock.Mock(status_code=429, headers={}), body=None)


class Strada(unittest.TestCase):
    """Un router, un Claude e un Claude Code finti: `partiti` ha tutto ciò che è uscito, in ordine."""

    def setUp(self):
        self.partiti: list[str] = []
        self.ufficio: list[dict] = []
        self.risposta = R(content="fatto", tool_calls=None)
        self.esiti: list[Exception] = []
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        client, claude = mock.Mock(), mock.Mock()
        client.chat.completions.with_raw_response.create.side_effect = self.router
        claude.messages.create.side_effect = self.claude
        for bersaglio, nome, valore in (
                (mg, "_get_client", lambda: client), (mg, "_get_claude_client", lambda: claude),
                (mg, "claude_ready", lambda: None), (mg, "claude_code_ready", lambda: None),
                (mg, "claude_code_command", lambda: "/bin/claude"), (mg, "refresh_provider_status", lambda: []),
                (mg, "COOLDOWN_FILE", Path(cartella.name) / "pause.json"), (mg, "PAUSA_RUNS", Path(cartella.name)),
                (mg, "_cooldown_until", {}), (mg, "_rate_strikes", {}), (mg, "_remember_provider", lambda *a: None),
                (mg, "CASCADE_RETRY_DELAYS", []), (mg.time, "sleep", lambda s: None),
                (mg.subprocess, "run", self.claude_code),
                (visual_office, "llm_call", lambda **info: self.ufficio.append(info))):
            pezzo = mock.patch.object(bersaglio, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)

    def segna(self, cosa):
        self.partiti.append(json.dumps(cosa, ensure_ascii=False, default=str))
        if self.esiti:
            raise self.esiti.pop(0)

    def router(self, **richiesta):
        self.segna(richiesta)
        return R(parse=lambda: R(choices=[R(message=self.risposta)], usage=None), headers={})

    def claude(self, **richiesta):
        self.segna(richiesta)
        return R(stop_reason="end_turn", content=[R(type="text", text="fatto")], usage=R(input_tokens=1, output_tokens=1))

    def claude_code(self, comando, **resto):
        self.segna([comando, resto["input"]])
        return subprocess.CompletedProcess(comando, 0, json.dumps({"result": "fatto"}), "")

    def pulito(self, quanti=1, coperta=COPERTA):
        self.assertEqual(len(self.partiti), quanti)
        for testo in self.partiti:
            self.assertNotIn(FINTA[:12], testo)
            self.assertIn(coperta, testo)
        self.assertNotIn(FINTA[:12], json.dumps(self.ufficio, ensure_ascii=False, default=str))


class PartenzeTest(Strada):
    MESSAGGI = [{"role": "system", "content": f"regole {CHIAVE}"}, {"role": "user", "content": f"usa {CHIAVE} qui"}]

    def test_modelli_gratuiti(self):
        self.assertEqual(mg.call_free_model(self.MESSAGGI, chain=["m"]), "fatto")
        self.pulito()
        self.assertIn("usa ghp_… qui", self.partiti[0])

    def test_i_messaggi_di_chi_chiama_non_cambiano(self):
        messaggi = [{"role": "user", "content": f"usa {CHIAVE}"}]
        mg.call_free_model(messaggi, chain=["m"])
        self.assertEqual(messaggi, [{"role": "user", "content": f"usa {CHIAVE}"}])

    def test_claude(self):
        mg.call_free_model(self.MESSAGGI, chain=["claude-opus-5-6"])
        self.pulito()

    def test_claude_code(self):
        mg.call_free_model(self.MESSAGGI, chain=["claude-code/opus"])
        self.pulito()

    def test_ripiego_su_un_altro_modello(self):
        self.esiti = [errore_occupato(), errore_occupato()]
        mg.call_free_model(self.MESSAGGI, chain=["claude-code/opus", "m1", "m2"])
        self.pulito(3)

    def test_giro_ripetuto(self):
        self.esiti = [errore_occupato()]
        with mock.patch.object(mg, "CASCADE_RETRY_DELAYS", [1]):
            mg.call_free_model(self.MESSAGGI, chain=["m"])
        self.pulito(2)

    def test_strumenti_chiamate_risultati_e_descrizioni(self):
        argomenti = json.dumps({"testo": f"prima\n{CHIAVE}", "api_key": FINTA})
        risultato = json.dumps({"uscita": f"riga\n{CHIAVE}\n"})
        messaggi = [{"role": "user", "content": "vai"},
                    {"role": "assistant", "content": "", "tool_calls": [
                        {"id": "1", "type": "function", "function": {"name": "f", "arguments": argomenti}}]},
                    {"role": "tool", "tool_call_id": "1", "content": risultato}]
        strumenti = [{"type": "function", "function": {"name": "f", "description": f"usa {CHIAVE}"}}]
        for catena in (["m"], ["claude-opus-5-6"]):
            with self.subTest(catena):
                self.partiti.clear()
                mg.call_free_model_with_tools(messaggi, strumenti, chain=catena)
                self.pulito()
                self.assertEqual(self.partiti[0].count(COPERTA), 3)
        self.partiti.clear()
        mg.call_free_model_with_tools(messaggi, strumenti, chain=["m"])
        mandato = json.loads(self.partiti[0])["messages"]
        self.assertEqual(json.loads(mandato[1]["tool_calls"][0]["function"]["arguments"]),
                         {"testo": f"prima\n{COPERTA}", "api_key": "FINT…"})
        self.assertEqual(json.loads(mandato[2]["content"]), {"uscita": f"riga\n{COPERTA}\n"})

    def test_contesto_del_progetto(self):
        for contesto in ({"note": f"a\n{CHIAVE}"}, f"note {CHIAVE}"):
            with self.subTest(type(contesto).__name__):
                self.partiti.clear()
                mg.call_free_model([{"role": "user", "content": "vai"}], contesto, chain=["m"])
                self.pulito()

    def test_una_chiave_a_cavallo_del_taglio_non_esce_a_pezzi(self):
        """Il taglio dei testi lunghi spezzerebbe la chiave: la metà rimasta non avrebbe più una forma nota."""
        lungo = "a" * 40 + " " + CHIAVE + " " + "b" * 400
        messaggi = [{"role": "user", "content": "vai"}, {"role": "assistant", "content": lungo},
                    {"role": "user", "content": "ora"}]
        mg.call_free_model(messaggi, chain=["m"], max_chars=120)
        self.assertNotIn(FINTA[:4], self.partiti[0])
        self.partiti.clear()
        with mock.patch.object(mg, "MAX_CONTEXT_CHARS", 120):
            mg.call_free_model([{"role": "user", "content": "vai"}], lungo, chain=["m"])
        self.assertNotIn(FINTA[:4], self.partiti[0])

    def test_immagini_domanda_coperta_e_figura_intatta(self):
        with tempfile.TemporaryDirectory() as t:
            figura = Path(t) / "a.png"
            figura.write_bytes(b"figura" * 300_000)  # più di un milione di lettere: la figura non è una riga di testo
            with mock.patch.object(mg, "VISION_CHAIN", ["m"]):
                mg.call_vision_model(f"che cosa c'è? {CHIAVE}", figura)
        self.pulito()
        self.assertIn("data:image/png;base64," + mg.base64.b64encode(b"figura" * 300_000).decode(), self.partiti[0])

    def test_indirizzo_di_una_figura_con_dentro_un_segreto(self):
        parti = [{"type": "image_url", "image_url": {"url": f"https://nome:{FINTA}@sito.it/a.png"}}]
        mg.call_free_model([{"role": "user", "content": parti}], chain=["m"])
        self.pulito(coperta="FINT…@sito.it")


class FormeTest(unittest.TestCase):
    def test_il_corpo_di_una_chiave_privata(self):
        """Coprire solo la prima riga non basta: il segreto è quello che viene dopo."""
        for nome, dopo in (("intera", f"\n{CORPO}\n{CORPO}\nabCD12==\n{FINE}\nciao"),
                           ("senza fine", f"\n{CORPO}\n{CORPO}"),
                           ("con le intestazioni", f"\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES,AB12\n\n{CORPO}\n{FINE}"),
                           ("scritta nel codice", f'\\n"\n    "{CORPO}\\n"\n    "{CORPO}\\n{FINE}"'),
                           ("con i numeri di riga", f"\n12\t{CORPO}\n13\t{CORPO}\n")):
            with self.subTest(nome):
                coperto = mg._copri(f"prima\n{PRIVATA}{dopo}")
                self.assertNotIn("abCD12", coperto)
                self.assertTrue(coperto.startswith("prima\n----…"))
                self.assertEqual(coperto.endswith("ciao"), nome == "intera")

    def test_testo_scritto_con_le_barre(self):
        """Un testo JSON tagliato non si apre più, ma la chiave dopo «barra n» c'è ancora."""
        for testo in ('{"uscita": "riga\\n' + CHIAVE, '{\\"api_key\\": \\"' + FINTA + '\\"',
                      '{"env": "A=1\\nMIO_TOKEN=' + FINTA + '"}', '{"env": "MIO_TOKEN=' + FINTA + '"}',
                      'x \\\\n' + CHIAVE, 'a\\u000a' + CHIAVE):
            with self.subTest(testo[:14]):
                self.assertNotIn(FINTA[:12], mg._copri(testo))

    def test_intorno_alla_chiave_non_cambia_niente(self):
        """Il resto del testo tiene le sue barre: chi riceve un file con una chiave finta non deve vederlo rovinato."""
        self.assertEqual(mg._copri('x = "a\\n' + CHIAVE + '\\tb"\ny = "\\n\\\\"'), 'x = "a\\nghp_…\\tb"\ny = "\\n\\\\"')
        due = mg._copri('"a\\n' + CHIAVE + '\\n' + CHIAVE + '\\nMIO_TOKEN=' + FINTA + '\\n"')
        self.assertEqual(due, '"a\\nghp_…\\nghp_…\\nMIO_TOKEN=FINT…\\n"')

    def test_chiave_doppia_in_un_testo_json(self):
        """Aprendo un JSON con due voci uguali resta solo l'ultima: la prima non deve passare inosservata."""
        self.assertNotIn(FINTA[:12], mg._copri('{"a": "x\\n' + CHIAVE + '", "a": "ok"}'))

    def test_chiave_con_i_byte_zero_in_mezzo(self):
        self.assertNotIn(FINTA[:12], mg._copri("\0".join(CHIAVE)).replace("\0", ""))

    def test_nome_da_segreto_e_valore_nelle_voci(self):
        self.assertEqual(mg._copri({"password": FINTA, "nome": FINTA, CHIAVE: 1, "n": (1.5, None, True)}),
                         {"password": "FINT…", "nome": FINTA, COPERTA: 1, "n": [1.5, None, True]})

    def test_coprire_due_volte_non_cambia_altro(self):
        una = mg._copri(f"{PRIVATA}\n{CORPO}\n{FINE}\n{CHIAVE}")
        self.assertEqual(mg._copri(una), una)

    def test_i_testi_normali_restano_identici(self):
        for testo in ("", "def f(token):\n    return token\\n", '{"a": 1,\n  "b": "x\\ny"}', "[non è json", "C:\\nuova\\t"):
            with self.subTest(testo):
                self.assertEqual(mg._copri(testo), testo)

    def test_i_file_del_progetto_restano_identici(self):
        """Il codice normale non si rovina: zero righe cambiate nei programmi e nelle guide della casa."""
        casa = Path(mg.__file__).resolve().parent
        file = [f for modo in ("*.py", "tools/*.py", "tools/**/*.sh", "docs/guida/*.md", "*.json")
                for f in casa.glob(modo) if "node_modules" not in f.parts]
        self.assertGreater(len(file), 50)
        cambiati = [str(f.relative_to(casa)) for f in file
                    if mg._copri(testo := f.read_text(encoding="utf-8")) != testo]
        self.assertEqual(cambiati, [])


class ControlloCadutoTest(Strada):
    MESSAGGI = [{"role": "user", "content": f"usa {CHIAVE}"}]

    def test_se_il_controllo_cade_non_parte_niente(self):
        catene = (["m"], ["claude-opus-5-6"], ["claude-code/opus", "m"])
        for guasto in (RuntimeError(CHIAVE), ValueError(CHIAVE), mg.AllModelsFailed(CHIAVE)):
            for catena in catene:
                with self.subTest(guasto=type(guasto).__name__, catena=catena), \
                        mock.patch.object(mg.workspace, "copri_segreti", side_effect=guasto), \
                        self.assertLogs("model_gateway", "ERROR") as registro, \
                        self.assertRaises(mg.ControlloChiaviCaduto) as caduto:
                    mg.call_free_model(self.MESSAGGI, chain=catena)
                self.assertEqual(self.partiti, [])
                self.assertIn("messaggio non è partito", str(caduto.exception))
                self.assertNotIn(FINTA[:12], str(caduto.exception) + str(registro.output) + str(self.ufficio))
                self.assertTrue(caduto.exception.__suppress_context__)
        self.assertFalse(self.ufficio[-1]["ok"])

    def test_vale_anche_per_strumenti_e_immagini(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(mg.workspace, "copri_segreti", side_effect=RuntimeError("giù")), \
                self.assertLogs("model_gateway", "ERROR"):
            figura = Path(t) / "a.png"
            figura.write_bytes(b"png")
            with self.assertRaises(mg.ControlloChiaviCaduto):
                mg.call_free_model_with_tools(self.MESSAGGI, [], chain=["m"])
            with self.assertRaises(mg.ControlloChiaviCaduto):
                mg.call_vision_model("che c'è?", figura)
        self.assertEqual(self.partiti, [])

    def test_se_dopo_la_copertura_resta_una_chiave_non_parte(self):
        with mock.patch.object(mg.workspace, "copri_segreti", side_effect=lambda testo: testo), \
                self.assertLogs("model_gateway", "ERROR"), self.assertRaises(mg.ControlloChiaviCaduto):
            mg.call_free_model(self.MESSAGGI, chain=["m"])
        self.assertEqual(self.partiti, [])

    def test_una_risposta_senza_senso_del_controllo_non_parte(self):
        with mock.patch.object(mg.workspace, "copri_segreti", side_effect=lambda testo: testo + "."), \
                self.assertLogs("model_gateway", "ERROR"), self.assertRaises(mg.ControlloChiaviCaduto):
            mg.call_free_model([{"role": "user", "content": "ciao"}], chain=["m"])
        self.assertEqual(self.partiti, [])

    def test_un_dato_che_non_si_sa_leggere_non_parte(self):
        with self.assertLogs("model_gateway", "ERROR"), self.assertRaises(mg.ControlloChiaviCaduto):
            mg.call_free_model([{"role": "user", "content": [{"dati": CHIAVE.encode()}]}], chain=["m"])
        self.assertEqual(self.partiti, [])


class RegistriTest(Strada):
    MESSAGGI = [{"role": "user", "content": "vai"}]

    def test_la_risposta_del_modello_va_coperta_nell_ufficio_ma_non_a_chi_l_ha_chiesta(self):
        self.risposta = R(content=f"ecco {CHIAVE}", tool_calls=[
            R(model_dump=lambda exclude_none=True: {"function": {"arguments": json.dumps({"password": FINTA})}})])
        risposta = mg.call_free_model_with_tools(self.MESSAGGI, [], chain=["m"])
        self.assertEqual(risposta["content"], f"ecco {CHIAVE}")
        self.assertEqual(self.ufficio[0]["response"], f"ecco {COPERTA}")
        self.assertNotIn(FINTA[:12], str(self.ufficio))

    def test_errori_dei_fornitori(self):
        """Un fornitore può ripetere la chiave nel suo errore: non deve finire in registri, ufficio o eccezione."""
        risposta = mock.Mock(status_code=500, headers={})
        lungo = "x" * 280 + " " + CHIAVE  # il taglio a 300 lettere cade dentro la chiave
        for corpo in ({"error": {"message": f"chiave {CHIAVE}"}}, {"error": {"message": lungo}}, None):
            with self.subTest(str(corpo)[:30]), self.assertLogs("model_gateway", "WARNING") as registro:
                self.esiti = [mg.APIStatusError(f"no {CHIAVE}", response=risposta, body=corpo)]
                with self.assertRaises(mg.AllModelsFailed) as fine:
                    mg.call_free_model(self.MESSAGGI, chain=["m"])
                self.assertNotIn(FINTA[:4], str(fine.exception) + str(registro.output) + str(self.ufficio))

    def test_errore_che_esce_dalla_cascata(self):
        self.esiti = [mg.APIStatusError(f"no {CHIAVE}", response=mock.Mock(status_code=401, headers={}), body=None)]
        with self.assertRaises(mg.APIStatusError) as uscito:
            mg.call_free_model(self.MESSAGGI, chain=["m"])
        self.assertEqual(str(uscito.exception), f"no {COPERTA}")
        self.assertEqual(uscito.exception.message, f"no {COPERTA}")

    def test_errori_di_claude_code(self):
        lungo = "x" * 280 + " " + CHIAVE
        for uscita, stato in ((json.dumps({"result": f"limit {lungo}", "is_error": True}), 1),
                              (json.dumps({"result": lungo, "is_error": True}), 1), (lungo, 1)):
            with self.subTest(uscita[:20]), self.assertLogs("model_gateway", "WARNING") as registro, \
                    mock.patch("tools.limite_claude.segna_limite") as segna, \
                    mock.patch.object(mg.subprocess, "run",
                                      return_value=subprocess.CompletedProcess([], stato, uscita, "")), \
                    self.assertRaises(mg.AllModelsFailed) as fine:
                mg._cooldown_until.clear()
                mg.call_free_model(self.MESSAGGI, chain=["claude-code/opus"])
            self.assertNotIn(FINTA[:4], str(fine.exception) + str(registro.output) + str(segna.call_args))

    def test_se_il_controllo_cade_il_testo_non_si_mostra(self):
        with mock.patch.object(mg.workspace, "copri_segreti", side_effect=RuntimeError("giù")):
            self.assertEqual(mg._per_registro(CHIAVE), mg.TESTO_NASCOSTO)


if __name__ == "__main__":
    unittest.main()
