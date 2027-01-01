"""O51: dove c'è il portachiavi la casa chiede un biglietto per ogni domanda. Portachiavi vero, FreeLLMAPI e chiavi finti."""
from __future__ import annotations

import base64
import contextlib
import dataclasses
import http.server
import io
import json
import os
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

import model_gateway as mg
import start_house as sh
from tests.nel_recinto import serve_fuori_dal_recinto
from tests.test_portachiavi import ADESSO, CASA, FINTA, PAROLA, Base, _con
from tools import imagegen
from tools import portachiavi as pk

CHIAVE_DEL_MAC = "chiave-" + "finta-del-mac-0009"
MESSAGGI = [{"role": "user", "content": "ciao"}]
RISPOSTA = {"id": "1", "object": "chat.completion", "created": 1, "model": "x",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "eccomi"}}]}
TESTA = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


def riga(posto: str, utente: int, linea: str, stato: str = "0A") -> str:
    return f"   0: {posto} 00000000:0000 {stato} 00000000:00000000 00:00000000 00000000 {utente:5d}        0 {linea} 1 0 100 0 0 10 0\n"


class ConIlPortachiavi(Base):
    """Un portachiavi vero, aperto, con dietro un FreeLLMAPI finto che segna quello che riceve."""

    def setUp(self):
        super().setUp()
        self.viste: list[tuple[str, str, dict]] = []
        self.codici: list[int] = []      # le prossime risposte; finite quelle, sempre 200
        self.biglietti: list[tuple[str, str]] = []
        self.ascoltano = {(0, "1")}      # chi tiene aperta la porta di FreeLLMAPI
        self.cambia(pk, "chi_ascolta", lambda _porta: set(self.ascoltano))
        self.cambia(pk, "chi_chiama", lambda _linea: CASA)
        corta = self.cartella()
        self.cambia(pk, "INSTALLATO", (corta,))
        self.cambia(pk, "PORTA_CASA", corta / "p")
        self.p = pk.Portachiavi(self.dati(), pk.Regole(CASA, frozenset({"modello-a", "modello-b"})), registra=lambda _: None)
        self.p.apri(PAROLA)
        self.avvisi: list[str] = []
        self.cambia(self.p, "avvisa", lambda segno, _testo: self.avvisi.append(segno))
        vero = self.p.biglietto

        def biglietto(servizio, azione, modello=""):
            segno = vero(servizio, azione, modello)
            self.biglietti.append((azione, modello))
            return segno
        self.cambia(self.p, "biglietto", biglietto)
        self.freellmapi()
        acceso = pk.acceso(self.p, pk.PORTA_CASA, 0, None)
        self.cambia(pk, "PORTA_HTTP", acceso.__enter__())
        self.spento = False
        self.acceso = acceso
        self.addCleanup(self.spegni_il_programma)
        # nell'ambiente c'è ancora una chiave fissa: dove c'è il portachiavi non deve partire mai
        ambiente = mock.patch.dict(os.environ, {"FREELLMAPI_API_KEY": CHIAVE_DEL_MAC, "FREELLMAPI_BASE_URL": self.base,
                                                "GATEWAY_PROVIDER_STATUS": "0", "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9",
                                                "NO_PROXY": "", "no_proxy": ""})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        for nome, valore in {"_client": None, "_client_biglietti": None, "_cooldown_until": {}, "_fuori_elenco": {}, "_rate_strikes": {},
                             "_model_provider": {"x": "y"}, "_save_cooldowns": lambda: None, "_notify_office": lambda **_: None,
                             "_record_usage": lambda *_: None, "_remember_provider": lambda *_: None,
                             "CASCADE_RETRY_DELAYS": [0, 0]}.items():
            self.cambia(mg, nome, valore)
        self.cambia(mg.modelli_ammessi, "di_un_cliente", lambda _progetto: False)

    def freellmapi(self):
        prova = self

        class Finto(http.server.BaseHTTPRequestHandler):
            def _fai(self):
                dato = self.rfile.read(int(self.headers["Content-Length"] or 0))
                prova.viste.append((self.path, self.headers["Authorization"], json.loads(dato or b"{}")))
                codice = prova.codici.pop(0) if prova.codici else 200
                corpo = json.dumps(prova.dice(self.path) if codice == 200 else {"error": {"message": "finto"}}).encode()
                self.send_response(codice)
                self.send_header("Content-Type", "application/json")
                self.send_header("Retry-After", "7")
                self.send_header("X-Routed-Via", "groq/x")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            do_GET = do_POST = _fai  # noqa: N815

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Finto)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}/v1"
        pezza = mock.patch.dict(pk.SERVIZI, {"modelli": dataclasses.replace(pk.SERVIZI["modelli"], base=self.base)})
        pezza.start()
        self.addCleanup(pezza.stop)

    @staticmethod
    def dice(strada: str) -> dict:
        from PIL import Image
        if strada.endswith("/generations"):
            foto = io.BytesIO()
            Image.new("RGB", (64, 32)).save(foto, format="PNG")
            return {"data": [{"b64_json": base64.b64encode(foto.getvalue()).decode()}]}
        if strada.endswith("/models"):
            return {"data": [{"id": "modello-a", "available": True}]}
        if strada.endswith("/providers"):
            return {"providers": [{"platform": "groq", "status": "rate_limited", "resume_at": "2999-01-01T00:00:00Z"}]}
        return RISPOSTA

    def spegni_il_programma(self):
        if not self.spento:
            self.spento = True
            self.acceso.__exit__(None, None, None)

    def domanda(self, *catena):
        return mg._complete(MESSAGGI, list(catena or ["modello-a"]))

    def solo_la_chiave_del_portachiavi(self):
        self.assertEqual({chiave for _, chiave, _ in self.viste}, {f"Bearer {FINTA}"})


class GatewayTest(ConIlPortachiavi):
    def test_un_biglietto_per_ogni_domanda(self):
        for _ in range(3):
            self.assertEqual(self.domanda().content, "eccomi")
        self.assertEqual(self.biglietti, [("domanda", "modello-a")] * 3)
        self.assertEqual([v[0] for v in self.viste], ["/v1/chat/completions"] * 3)
        self.solo_la_chiave_del_portachiavi()

    def test_ogni_ripiego_ha_il_suo_biglietto(self):
        self.codici = [429]
        self.assertEqual(self.domanda("modello-a", "modello-b").content, "eccomi")
        self.assertEqual(self.biglietti, [("domanda", "modello-a"), ("domanda", "modello-b")])

    def test_modello_fuori_elenco_si_passa_al_prossimo_e_non_si_richiede(self):
        for _ in range(2):
            self.assertEqual(self.domanda("modello-z", "modello-a").content, "eccomi")
        self.assertEqual(self.biglietti, [("domanda", "modello-a")] * 2)
        self.assertEqual(len(self.p._rifiuti), 1)  # tanti no farebbero partire l'avviso «uso strano»
        with self.assertRaisesRegex(mg.AllModelsFailed, "elenco del portachiavi"):
            self.domanda("modello-z")

    def fermo(self, motivo):
        with self.assertRaisesRegex(mg.PortachiaviFermo, motivo) as preso:
            self.domanda("modello-a", "modello-b")
        self.assertTrue(preso.exception.definitivo)  # la sessione si ferma e lo dice, non riprova da sola
        self.assertEqual(self.viste, [])
        self.assertNotIn(CHIAVE_DEL_MAC, str(preso.exception))

    def test_chiavi_chiuse_o_spente_la_domanda_non_parte(self):
        self.p._lascia_tutto()
        self.fermo("scrivere la parola")
        self.assertEqual(len(self.p._rifiuti), 1)  # un no solo: niente giri a vuoto
        self.p.spegni()
        self.fermo("le riaccende Titolare")

    def test_programma_spento_la_domanda_non_parte(self):
        self.spegni_il_programma()
        self.fermo("non risponde")

    def test_biglietto_rifiutato_la_domanda_non_parte(self):
        self.cambia(pk, "biglietto_modelli", lambda *_: "biglietto-inventato")
        self.fermo("biglietto non valido")

    def test_un_altro_al_posto_di_freellmapi(self):
        self.ascoltano = {(CASA, "1")}
        self.fermo("risponde qualcun altro")
        self.assertEqual(self.avvisi, ["estraneo"])

    def test_un_403_di_freellmapi_resta_suo(self):
        self.codici = [403]
        with self.assertRaises(mg.PermissionDeniedError):
            self.domanda()

    def test_freellmapi_spento_come_sempre_si_prova_il_prossimo(self):
        self.ascoltano = set()
        with self.assertRaises(mg.AllModelsFailed) as preso:
            self.domanda("modello-a", "modello-b")
        self.assertFalse(preso.exception.definitivo)
        self.assertEqual(self.avvisi, [])

    def test_stato_dei_servizi_col_biglietto(self):
        self.cambia(mg, "_model_provider", {"modello-a": "groq"})
        with mock.patch.dict(os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}):
            self.assertEqual(mg.refresh_provider_status(force=True), ["modello-a"])
            self.spegni_il_programma()
            self.assertEqual(mg.refresh_provider_status(force=True), [])
        self.assertEqual(self.biglietti, [("fornitori", "")])
        self.solo_la_chiave_del_portachiavi()

    def test_sul_mac_come_prima(self):
        self.cambia(pk, "INSTALLATO", (Path("/non/c/e"),))
        self.spegni_il_programma()
        with mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}):
            self.assertEqual(self.domanda("modello-z").content, "eccomi")
        self.assertEqual(self.viste, [("/v1/chat/completions", f"Bearer {CHIAVE_DEL_MAC}", mock.ANY)])
        self.assertEqual(self.biglietti, [])


class ImmaginiTest(ConIlPortachiavi):
    def test_un_biglietto_per_ogni_tentativo(self):
        self.codici = [429]
        with mock.patch("time.sleep") as dorme:
            self.assertTrue(imagegen._from_gateway("un porto", 64, 32, 5))
        self.assertIn(mock.call(7), dorme.call_args_list)
        self.assertEqual(self.biglietti, [("immagine", "")] * 2)
        self.solo_la_chiave_del_portachiavi()

    def test_senza_portachiavi_non_parte_e_lo_dice(self):
        self.spegni_il_programma()
        with self.assertLogs(imagegen.log, "WARNING") as detto:
            self.assertIsNone(imagegen._from_gateway("un porto", 64, 32, 5))
        self.assertIn("portachiavi non risponde", detto.output[0])
        self.assertEqual(self.viste, [])

    def test_programma_che_cade_dopo_il_biglietto(self):
        self.cambia(pk, "biglietto_modelli", lambda *_: "x")
        self.spegni_il_programma()
        with self.no("non risponde"):
            pk.chiedi_ai_modelli("elenco")

    def test_errore_senza_un_motivo_leggibile(self):
        self.assertEqual(str(pk.RispostaNo(pk.Risposta(503, {}, b""))), "errore 503: nessun motivo")


class AvvioTest(ConIlPortachiavi):
    CONFIG = {"models": {"chain": ["modello-a", "modello-b"]}}

    def setUp(self):
        super().setUp()
        self.cambia(mg, "MODEL_CHAIN", ["modello-a", "modello-b"])
        self.cambia(mg, "configure", lambda *_: None)

    def test_con_la_chiave_nel_foglio_non_parte(self):
        with self.assertRaisesRegex(RuntimeError, "togli FREELLMAPI_API_KEY"):
            sh.check_freellmapi(self.CONFIG)
        self.assertEqual((self.viste, self.biglietti), ([], []))

    def test_senza_chiave_legge_i_modelli_col_biglietto(self):
        del os.environ["FREELLMAPI_API_KEY"]
        self.assertIn("1/2 modelli pronti", sh.check_freellmapi(self.CONFIG))
        self.assertEqual(self.biglietti, [("elenco", "")])
        self.solo_la_chiave_del_portachiavi()

    def test_portachiavi_chiuso_lo_dice(self):
        del os.environ["FREELLMAPI_API_KEY"]
        self.p._lascia_tutto()
        scritto = io.StringIO()
        with contextlib.redirect_stdout(scritto), mock.patch.object(sh, "check_postgres", str), mock.patch.object(sh, "check_chromadb", str), \
                mock.patch.object(sh, "check_claude", str), mock.patch.object(sh, "check_claude_code", str):
            self.assertFalse(sh.preflight({**self.CONFIG, "mobile": {"enabled": False}}))
        self.assertIn("scrivere la parola", scritto.getvalue())
        self.assertIn("portachiavi.py stato", scritto.getvalue())


class ChiAscoltaTest(Base):
    """Il portachiavi guarda chi c'è dall'altra parte prima di mandare la chiave."""

    def fogli(self, quattro: str, sei: str | None = ""):
        cartella = self.cartella()
        (cartella / "tcp").write_text(TESTA + quattro)
        if sei is not None:
            (cartella / "tcp6").write_text(TESTA + sei)
        self.cambia(pk, "ASCOLTI", (cartella / "tcp", cartella / "tcp6"))

    def test_legge_chi_puo_ricevere_la_chiamata(self):
        self.assertEqual([str(foglio) for foglio in pk.ASCOLTI], ["/proc/net/tcp", "/proc/net/tcp6"])
        # 0BB9 = 3001. Non contano: un'altra porta, un collegamento già aperto, un altro indirizzo
        self.fogli(riga("0100007F:0BB9", 0, "11") + riga("00000000:0BB9", 1002, "12") + riga("0100007F:0BBA", 5, "13")
                   + riga("0100007F:0BB9", 6, "14", "01") + riga("0200007F:0BB9", 7, "15"),
                   riga("0" * 32 + ":0BB9", 1003, "16") + riga("0000000000000000FFFF00000100007F:0BB9", 1004, "17")
                   + riga("0" * 24 + "01000000:0BB9", 8, "18"))
        self.assertEqual(pk.chi_ascolta(3001), {(0, "11"), (1002, "12"), (1003, "16"), (1004, "17")})
        self.fogli(riga("0100007F:0BB9", 0, "11"), None)
        self.assertEqual(pk.chi_ascolta(3001), {(0, "11")})

    def test_senza_elenco_la_domanda_non_parte(self):
        self.cambia(pk, "ASCOLTI", (Path("/non/c/e"), Path("/non/c/e/6")))
        with mock.patch.object(pk.http.client, "HTTPConnection") as linea, self.assertRaises(OSError):
            pk.chiama("GET", "http://127.0.0.1:3001/v1/models", {}, None, 5, padrone=0)
        linea.return_value.connect.assert_not_called()
        self.fogli("", riga("0" * 32 + ":0BB9", 0, "16"))
        pk.ASCOLTI[0].unlink()  # metà elenco non basta
        with self.assertRaises(FileNotFoundError):
            pk.chi_ascolta(3001)

    def manda(self, *presenze):
        """Chiama con un elenco diverso a ogni sguardo; dice se è partito qualcosa."""
        with mock.patch.object(pk, "chi_ascolta", side_effect=presenze), mock.patch.object(pk.http.client, "HTTPConnection") as tipo:
            tipo.return_value.getresponse.return_value.read.return_value = b""
            try:
                pk.chiama("GET", "http://127.0.0.1:3001/v1/models", {"Authorization": "x"}, None, 5, padrone=0)
            finally:
                self.partite = tipo.return_value.request.call_count

    def test_la_chiave_parte_solo_se_c_e_sempre_lui(self):
        lui, altro = {(0, "1")}, {(CASA, "2")}
        self.manda(lui, lui)
        self.assertEqual(self.partite, 1)
        for presenze in ((altro,), (lui | altro,), (lui, altro), (lui, {(0, "3")})):
            with self.subTest(presenze=presenze), self.assertRaises(pk.Estraneo):
                self.manda(*presenze)
            self.assertEqual(self.partite, 0)
        for presenze in ((set(),), (lui, set())):
            with self.subTest(presenze=presenze), self.assertRaises(ConnectionRefusedError):
                self.manda(*presenze)
            self.assertEqual(self.partite, 0)

    def test_per_i_modelli_il_padrone_e_root_e_l_avviso_parte(self):
        banco = self.banco()
        self.assertEqual(pk.SERVIZI["modelli"].padrone, 0)
        banco.rete.risposte["3001"] = pk.Estraneo("qualcun altro")
        p = _con(banco)
        with self.no("qualcun altro"):
            p.inoltra("GET", "/modelli/models", p.biglietto("modelli", "elenco"), b"")
        self.assertEqual(banco.rete.padroni[-2:], [0, None])  # la domanda ai modelli, poi l'avviso
        self.assertIn("al posto di FreeLLMAPI", banco.rete.avvisi()[-1])
        self.assertEqual(banco.ora[0], ADESSO)

    @serve_fuori_dal_recinto("server")
    @unittest.skipUnless(sys.platform == "linux", "l'elenco di chi ascolta c'è solo su Linux, e il portachiavi gira solo lì")
    def test_dal_vero_su_linux(self):
        with socket.create_server(("127.0.0.1", 0)) as porta:
            numero = porta.getsockname()[1]
            self.assertEqual({utente for utente, _ in pk.chi_ascolta(numero)}, {os.getuid()})
            with self.assertRaises(pk.Estraneo):
                pk.chiama("GET", f"http://127.0.0.1:{numero}/", {}, None, 5, padrone=os.getuid() + 1)
            porta.settimeout(0.2)
            with self.assertRaises(TimeoutError):  # non si è nemmeno collegato
                porta.accept()
        self.assertEqual(pk.chi_ascolta(numero), set())


class InstallatoTest(Base):
    def test_fermo_non_vuol_dire_assente(self):
        cartella = self.cartella()
        self.cambia(pk, "INSTALLATO", (cartella / "etc", cartella / "opt"))
        self.assertFalse(pk.c_e())
        (cartella / "opt").symlink_to("/non/c/e")
        self.assertTrue(pk.c_e())

    def test_la_casa_non_ha_bisogno_di_cryptography(self):
        codice = "import sys; sys.modules['cryptography'] = None; from tools import portachiavi; print(portachiavi.VITA_BIGLIETTO)"
        esito = pk.subprocess.run([sys.executable, "-c", codice], capture_output=True, text=True, check=False,
                                  cwd=Path(pk.__file__).resolve().parent.parent)
        self.assertEqual(esito.stdout.strip(), "300", esito.stderr)


if __name__ == "__main__":
    unittest.main()
