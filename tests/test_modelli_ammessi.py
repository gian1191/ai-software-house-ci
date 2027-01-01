"""O47: il codice di un cliente arriva solo ai modelli ammessi. I modelli sono finti: si guarda che cosa parte davvero."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import model_gateway as mg
import orchestrator
from tools import modelli_ammessi as ma
from tools import recinto, revisore, revisore_revisiona, visual_office, workspace

OGGI = date(2027, 1, 15)


class GiornoFermo(date):
    @classmethod
    def today(cls):
        return OGGI


MESSAGGI = [{"role": "user", "content": "codice del cliente"}]


def servizio(**cambi):
    return {"nome": "buono", "pagina": "https://esempio.test/dati", "letta_il": OGGI.isoformat(), "non_addestra": True,
            "non_fa_leggere": True, "modelli": {"m-buono": "buono:m/1", "m-buono2": "buono:m/2"}, **cambi}


class ConFoglio(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.posto = Path(cartella.name).resolve()
        self.foglio = self.posto / "foglio.json"
        self.mio, self.cliente = self.posto / "mio", self.posto / "cliente"
        self.mio.mkdir()
        self.cliente.mkdir()
        self.metti(ma, "FOGLIO", self.foglio)
        self.metti(ma, "date", GiornoFermo)
        self.scrivi(servizio())

    def metti(self, dove, nome, valore):
        pezzo = mock.patch.object(dove, nome, valore)
        pezzo.start()
        self.addCleanup(pezzo.stop)

    def scrivi(self, *servizi, miei=None):
        self.foglio.write_text(json.dumps({"servizi": servizi, "progetti_miei": [str(self.mio)] if miei is None else miei}),
                               encoding="utf-8")


class FoglioTest(ConFoglio):
    def test_servizio_in_regola(self):
        self.assertEqual(ma.nome_ammesso("m-buono"), "buono:m/1")
        self.assertIsNone(ma.nome_ammesso("altro"))

    def test_la_data_della_lettura(self):
        for giorni, ammesso in ((0, True), (ma.VALE_GIORNI, True), (ma.VALE_GIORNI + 1, False), (-1, False)):
            with self.subTest(giorni):
                self.scrivi(servizio(letta_il=(OGGI - timedelta(days=giorni)).isoformat()))
                self.assertEqual(ma.nome_ammesso("m-buono", oggi=OGGI) is not None, ammesso)

    def test_quello_che_manca_o_non_torna_vale_no(self):
        for cambio in ({"letta_il": None}, {"letta_il": "ieri"}, {"non_addestra": False}, {"non_addestra": "true"},
                       {"non_fa_leggere": False}, {"non_fa_leggere": None}, {"pagina": ""}, {"pagina": None}, {"modelli": []},
                       {"nome": ""}, {"nome": None}, {"modelli": {"m-buono": 3}}):
            with self.subTest(cambio):
                self.scrivi(servizio(**cambio))
                self.assertIsNone(ma.nome_ammesso("m-buono"))
        senza_data = servizio()
        del senza_data["letta_il"]
        self.scrivi("non è un servizio", senza_data)
        self.assertIsNone(ma.nome_ammesso("m-buono"))

    def test_un_nome_che_non_obbliga_il_router_non_passa(self):
        for nome in ("m-buono", "m/1", "altro:m/1", "buono:", "auto"):
            with self.subTest(nome):
                self.scrivi(servizio(modelli={"m-buono": nome}))
                self.assertIsNone(ma.nome_ammesso("m-buono"))

    def test_un_servizio_diretto_vale_solo_per_la_sua_strada(self):
        self.scrivi(servizio(nome=ma.API_CLAUDE, modelli={"claude-x": "claude-x", "furbo": "anthropic:furbo"}))
        self.assertEqual(ma.nome_ammesso("claude-x", ma.API_CLAUDE), "claude-x")
        self.assertIsNone(ma.nome_ammesso("claude-x", ma.ABBONAMENTO_CLAUDE))
        self.assertIsNone(ma.nome_ammesso("furbo", ma.API_CLAUDE))
        self.assertIsNone(ma.nome_ammesso("furbo"))

    def test_foglio_che_manca_o_rovinato(self):
        for testo in (None, "", "{", "[]", "3", "{}", '{"servizi": 3, "progetti_miei": "/"}'):
            with self.subTest(testo):
                if testo is None:
                    self.foglio.unlink()
                else:
                    self.foglio.write_text(testo, encoding="utf-8")
                self.assertIsNone(ma.nome_ammesso("m-buono"))
                self.assertTrue(ma.di_un_cliente(self.mio))

    def test_di_chi_e_il_progetto(self):
        self.assertFalse(ma.di_un_cliente(self.mio))
        self.assertTrue(ma.di_un_cliente(self.cliente))
        self.assertTrue(ma.di_un_cliente(None))
        self.assertTrue(ma.di_un_cliente(self.posto / "non-esiste"))
        dentro = self.mio / "cliente"
        dentro.mkdir()
        self.assertTrue(ma.di_un_cliente(dentro), "una cartella dentro la mia non è mia")

    def test_il_progetto_non_puo_dirsi_mio_da_solo(self):
        (self.cliente / "house-config.json").write_text('{"project": {"cliente": false}, "progetti_miei": ["."]}', encoding="utf-8")
        (self.cliente / "modelli_ammessi.json").write_text('{"progetti_miei": ["."]}', encoding="utf-8")
        self.assertTrue(ma.di_un_cliente(self.cliente))

    def test_come_si_scrive_una_cartella_mia(self):
        with mock.patch.dict("os.environ", {"HOME": str(self.posto)}):
            self.scrivi(servizio(), miei=["~/mio"])
            self.assertFalse(ma.di_un_cliente(self.mio))
        self.scrivi(servizio(), miei=["."])
        self.assertFalse(ma.di_un_cliente(ma.CASA))
        self.assertTrue(ma.di_un_cliente(self.mio))
        self.scrivi(servizio(), miei=["", "mio", "..", 3, None, str(self.posto / "sparita")])
        self.assertTrue(ma.di_un_cliente(self.mio))


class StradaTest(ConFoglio):
    """Un router, un Claude e un Claude Code finti: `partiti` ha il nome di ogni modello chiamato davvero."""

    def setUp(self):
        super().setUp()
        self.partiti: list[str] = []
        self.esiti: list = []
        self.attese: list = []
        client, claude = mock.Mock(), mock.Mock()
        client.chat.completions.with_raw_response.create.side_effect = self.router
        claude.messages.create.side_effect = self.claude
        for bersaglio, nome, valore in (
                (mg, "_get_client", lambda: client), (mg, "_get_claude_client", lambda: claude), (mg, "claude_ready", lambda: None),
                (mg, "claude_code_ready", lambda: None), (mg, "claude_code_command", lambda: "/bin/claude"),
                (mg, "refresh_provider_status", lambda: []), (mg, "COOLDOWN_FILE", self.posto / "pause.json"),
                (mg, "PAUSA_RUNS", self.posto), (mg, "_cooldown_until", {}), (mg, "_rate_strikes", {}),
                (mg, "_remember_provider", lambda *a: None), (mg, "CASCADE_RETRY_DELAYS", [1, 1]),
                (mg.time, "sleep", self.attese.append), (mg.subprocess, "run", self.claude_code),
                (visual_office, "llm_call", lambda **info: None), (mg, "_progetto", self.cliente)):
            self.metti(bersaglio, nome, valore)

    def router(self, model, **resto):
        self.partiti.append(model)
        esito = self.esiti.pop(0) if self.esiti else model.replace(":", "/", 1)
        if isinstance(esito, Exception):
            raise esito
        messaggio = R(content="fatto", tool_calls=None)
        return R(parse=lambda: R(choices=[R(message=messaggio)], usage=None), headers={"x-routed-via": esito} if esito else {})

    def claude(self, model, **resto):
        self.partiti.append(model)
        return R(stop_reason="end_turn", content=[R(type="text", text="fatto")], usage=R(input_tokens=1, output_tokens=1))

    def claude_code(self, comando, **resto):
        self.partiti.append("claude-code/" + comando[comando.index("--model") + 1])
        return subprocess.CompletedProcess(comando, 0, json.dumps({"result": "fatto"}), "")

    def chiedi(self, *catena):
        return mg.call_free_model(MESSAGGI, chain=list(catena))

    def fermo(self, *catena):
        with self.assertRaises(mg.ModelloNonAmmesso) as fine:
            self.chiedi(*catena)
        return str(fine.exception)

    def test_modello_non_ammesso_non_parte_niente(self):
        testo = self.fermo("altro", "claude-opus-5-6", "claude-code/opus")
        self.assertEqual(self.partiti, [])
        self.assertEqual(self.attese, [], "aspettare non serve")
        self.assertIn("di un cliente", testo)

    def test_modello_ammesso_parte_con_il_nome_che_obbliga_il_servizio(self):
        self.assertEqual(self.chiedi("altro", "m-buono"), "fatto")
        self.assertEqual(self.partiti, ["buono:m/1"])

    def test_ripiego_su_un_modello_non_ammesso_si_ferma(self):
        self.esiti = [mg.RateLimitError("429", response=mock.Mock(status_code=429, headers={}), body=None) for _ in range(3)]
        with self.assertRaises(mg.AllModelsFailed) as fine:
            self.chiedi("m-buono", "altro", "claude-opus-5-6")
        self.assertEqual(self.partiti, ["buono:m/1"] * 3)
        self.assertNotIsInstance(fine.exception, mg.ModelloNonAmmesso, "il modello ammesso può tornare libero: si riprova")

    def test_ripiego_su_un_modello_ammesso(self):
        self.esiti = [mg.RateLimitError("429", response=mock.Mock(status_code=429, headers={}), body=None)]
        self.assertEqual(self.chiedi("m-buono", "altro", "m-buono2"), "fatto")
        self.assertEqual(self.partiti, ["buono:m/1", "buono:m/2"])

    def test_la_catena_di_riserva_non_scavalca_il_controllo(self):
        with mock.patch.object(mg, "claude_ready", lambda: "spento"), mock.patch.object(mg, "MODEL_CHAIN", ["altro"]):
            self.fermo("claude-opus-5-6")
        self.assertEqual(self.partiti, [])

    def test_foglio_che_manca_nessuno_ammesso(self):
        self.foglio.unlink()
        self.fermo("m-buono")
        self.assertEqual(self.partiti, [])

    def test_senza_segno_vale_cliente(self):
        mg.per_progetto(None)
        self.fermo("altro")
        mg.per_progetto("")
        self.fermo("altro")
        self.assertEqual(self.partiti, [])

    def test_un_progetto_mio_usa_tutti_con_il_nome_di_sempre(self):
        mg.per_progetto(str(self.mio))
        self.chiedi("m-buono")
        self.chiedi("altro")
        self.chiedi("claude-opus-5-6")
        self.chiedi("claude-code/opus")
        self.assertEqual(self.partiti, ["m-buono", "altro", "claude-opus-5-6", "claude-code/opus"])

    def test_claude_passa_solo_se_e_nel_foglio(self):
        self.scrivi(servizio(nome=ma.API_CLAUDE, modelli={"claude-opus-5-6": "claude-opus-5-6"}))
        self.chiedi("claude-code/opus", "claude-opus-5-6")
        self.assertEqual(self.partiti, ["claude-opus-5-6"])

    def test_se_risponde_un_altro_servizio_si_ferma(self):
        for altro in ("altro/m", ""):
            with self.subTest(altro):
                self.partiti.clear()
                self.esiti = [altro]
                self.assertIn("doveva rispondere buono", self.fermo("m-buono", "m-buono2"))
                self.assertEqual(self.partiti, ["buono:m/1"])

    def test_strumenti_e_immagini(self):
        immagine = self.posto / "foto.png"
        immagine.write_bytes(b"png")
        with self.assertRaises(mg.ModelloNonAmmesso):
            mg.call_free_model_with_tools(MESSAGGI, [], chain=["altro"])
        with mock.patch.object(mg, "VISION_CHAIN", ["altro"]), self.assertRaises(mg.ModelloNonAmmesso):
            mg.call_vision_model("guarda", immagine)
        self.assertEqual(self.partiti, [])


    def revisiona(self, radice):
        """Il Revisore vero fino al modello, con le differenze e le prove finte."""
        with mock.patch.object(revisore_revisiona, "diff_del_ramo", return_value=("c" * 40, "+riga")), \
                mock.patch.object(revisore_revisiona.pr_solo_vuoti, "solo_file_vuoti", return_value=False), \
                mock.patch.object(revisore_revisiona.unione_giudizio, "giudizio_richiesta", return_value=None), \
                mock.patch.object(revisore, "MODELLO", "claude-code/sonnet"), \
                mock.patch("tools.limite_claude.pausa_attiva", return_value=(False, None)), \
                mock.patch.object(mg, "configure"):
            return revisore_revisiona.revisiona(str(radice), "tema", "richiesta", raccogli=lambda *a: "")

    def test_il_revisore_lavora_sulla_casa_anche_da_una_copia(self):
        self.scrivi(servizio(), miei=["."])
        vera = self.posto / "casa-vera"
        vera.mkdir()
        with mock.patch.object(recinto, "case_della_casa", return_value=[ma.CASA, vera]):
            for radice in (ma.CASA, vera):
                with self.subTest(radice):
                    self.partiti.clear()
                    mg.per_progetto(None)
                    self.revisiona(radice)
                    self.assertEqual(set(self.partiti), {"claude-code/sonnet"})

    def test_il_revisore_su_un_altro_deposito_resta_fermo(self):
        self.scrivi(servizio(), miei=["."])
        mg.per_progetto(ma.CASA)
        self.assertFalse(self.revisiona(self.cliente)[0])
        self.assertEqual(self.partiti, [])


class CasaTest(unittest.TestCase):
    def test_un_programma_nuovo_parte_senza_progetto(self):
        codice = "import model_gateway as m; print(m._progetto)"
        esito = subprocess.run([sys.executable, "-c", codice], cwd=ma.CASA, capture_output=True, text=True, timeout=60)
        self.assertEqual(esito.stdout.strip(), "None", esito.stderr)

    def test_il_foglio_vero_si_legge_ed_e_protetto(self):
        foglio = json.loads(ma.FOGLIO.read_text(encoding="utf-8"))
        for voce in foglio["servizi"]:
            letta = date.fromisoformat(voce["letta_il"])
            for modello, chiamato in voce["modelli"].items():
                with self.subTest(modello):
                    self.assertEqual(ma.nome_ammesso(modello, oggi=letta), chiamato)
        for protetto in ("tools/modelli_ammessi.json", "tools/modelli_ammessi.py"):
            self.assertIsNotNone(workspace.check_path(protetto, workspace.DEFAULT_PROTECTED), protetto)

    def test_i_progetti_che_titolare_ha_detto_suoi(self):
        self.assertEqual(json.loads(ma.FOGLIO.read_text(encoding="utf-8"))["progetti_miei"], [".", "~/progetti/mio-progetto"])
        self.assertFalse(ma.di_un_cliente(ma.CASA))

    def test_la_casa_dice_al_gateway_su_quale_progetto_lavora(self):
        config = {"models": {}, "project": {"path": "/p"}, "workflow": {}}
        with mock.patch.object(orchestrator.model_gateway, "per_progetto") as detto, \
                mock.patch.object(orchestrator.model_gateway, "configure"), \
                mock.patch.object(orchestrator.model_gateway, "USAGE_HOOK", None), \
                mock.patch.object(orchestrator.visual_office, "activate"), \
                mock.patch.object(orchestrator, "database_url", side_effect=KeyError("basta")), self.assertRaises(KeyError):
            orchestrator.run(config, "fai", "t")
        detto.assert_called_once_with("/p")


if __name__ == "__main__":
    unittest.main()
