"""L'installazione del programma dei sì (ordine O41, seconda parte): Cloudflare, Telegram e GitHub finti, il programma vero."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import itertools
import json
import os
import re
import runpy
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import requests
from cryptography.hazmat.primitives import serialization

from tests.test_portiere_si import IO, ORA, Mondo, sha
from tools import portiere_si as si, portiere_si_installa as ins, portiere_si_qr as qr

INDIRIZZO = "https://si-per-main.casa.workers.dev"


def subito(domanda):
    """Il GitHub finto risponde senza aspettare: qui dentro un altro `asyncio.run` non può partire."""
    try:
        domanda.send(None)
    except StopIteration as fatto:
        return fatto.value
    raise AssertionError("il GitHub finto non deve aspettare")


class Rete:
    """Cloudflare, Telegram e GitHub finti. Il programma caricato è quello vero, con le chiavi che riceve."""

    def __init__(self):
        self.adesso, self.github = ORA, Mondo()
        file = {"README.md": "a"}
        vecchia = self.github.salva("Unisce la PR 9: Per: una cosa", file)
        self.punta = self.github.salva("Unisce la PR 10: Per: un'altra", {"README.md": "b"}, vecchia)
        self.github.rami |= {"main": self.github.salva(f"Promozione da sviluppo {vecchia}: una cosa", file), "sviluppo": self.punta}
        self.scrive_github = 403
        self.conti = [{"id": "conto"}]
        self.programmi: list[dict] = []
        self.sotto: str | None = "casa"
        self.nome_bot = "casa_si_bot"
        self.arrivi: list[dict] = []
        self.chiamate: list[tuple] = []
        self.foglio: dict = {}
        self.sportello: si.Sportello | None = None
        self.dorme = 0  # quante volte il programma non risponde, appena caricato
        self.stampato: list[str] = []
        self.conta = itertools.count(100)
        self.risposte = ["sì", ""]
        self.aperte: list[str] = []
        self.ogni_attesa = lambda: None
        self.avvisi: list[tuple[str, str]] = []
        self.cartella = tempfile.TemporaryDirectory()
        self.foglio_mac = Path(self.cartella.name, "sua", "computer.json")
        self.chiavi = ["github-chiave", "cloud-chiave", "9:bot-chiave"]

    def attrezzi(self):
        return ins.Attrezzi(self.chiedi, lambda _: self.chiavi.pop(0), lambda testo: self.stampato.append(testo) or self.risposte.pop(0),
                            self.di, self.apre, lambda: self.adesso, self.dormi,
                            lambda *avviso: self.avvisi.append(avviso), self.foglio_mac)

    def di(self, testo):
        self.stampato.append(testo)
        if numero := re.search(r"scrivigli questo numero: (\d{6})", testo):
            self.arrivi += [self.messaggio(1, 2002, "000000"), self.messaggio(2, 3, numero[1], "group"), self.messaggio(3, IO, numero[1])]

    @staticmethod
    def messaggio(numero, chi, testo, dove="private"):
        return {"update_id": numero, "message": {"from": {"id": chi}, "chat": {"type": dove}, "text": testo}}

    def dormi(self, secondi):
        self.adesso += secondi
        self.ogni_attesa()

    def apre(self, indirizzo):
        self.aperte.append(urllib.request.urlopen(indirizzo).read().decode())

    def chiedi(self, metodo, indirizzo, testate=None, **scelte):
        self.chiamate.append((metodo, indirizzo, testate, scelte))
        if indirizzo.startswith(ins.CLOUDFLARE):
            return self.cloudflare(metodo, indirizzo.removeprefix(ins.CLOUDFLARE), scelte)
        if indirizzo.startswith(ins.TELEGRAM):
            return self.telegram(indirizzo.rpartition("/")[2], scelte["json"])
        if indirizzo.startswith(INDIRIZZO):
            if self.dorme:
                self.dorme -= 1
                return 404, None
            return asyncio.run(self.sportello.porta(metodo, indirizzo.removeprefix(INDIRIZZO), testate.get, json.dumps(scelte["json"])))
        if indirizzo.endswith("/git/refs"):
            return self.scrive_github, {}
        return 200, subito(self.github.chiedi(metodo, indirizzo, testate, scelte["json"]))

    def telegram(self, cosa, dati):
        if cosa == "getUpdates":
            self.adesso += 20
            nuovi = [uno for uno in self.arrivi if uno["update_id"] >= dati["offset"]]
            return 200, {"ok": True, "result": nuovi}
        return 200, {"ok": True, "result": {"username": self.nome_bot} if cosa == "getMe" else True}

    def cloudflare(self, metodo, strada, scelte):
        risultato = {}
        if strada == "/accounts":
            risultato = self.conti
        elif strada.endswith("/scripts"):
            risultato = self.programmi
        elif (metodo, strada) == ("GET", "/accounts/conto/workers/subdomain"):
            if not self.sotto:
                return 404, {"success": False, "errors": [{"message": "non c'è"}]}
            risultato = {"subdomain": self.sotto}
        elif (metodo, strada) == ("PUT", "/accounts/conto/workers/subdomain"):
            self.sotto = scelte["json"]["subdomain"]
            risultato = scelte["json"]
        elif metodo == "PUT":
            if not self.sotto:  # il Cloudflare vero risponde così, visto il 2/1/2027
                return 403, {"success": False, "errors": [{"message": "manca l'indirizzo workers.dev"}]}
            self.foglio = json.loads(scelte["files"]["metadata"][1])
            nomi = {uno["name"].lower(): uno["text"] for uno in self.foglio["bindings"] if uno["type"] == "secret_text"}

            async def firma(chiave, testo):
                return serialization.load_der_private_key(base64.b64decode(chiave), None).sign(testo)
            self.sportello = si.Sportello(si.Chiavi(**nomi), {}, lambda _: None, self.github.chiedi, firma, lambda: self.adesso)
        return 200, {"success": True, "result": risultato}

    def al_bot(self, **cosa):
        parola = self.sportello.chiavi.parola_telegram
        testate = {"X-Telegram-Bot-Api-Secret-Token": parola}
        asyncio.run(self.sportello.porta("POST", "/telegram", testate.get, json.dumps({"update_id": next(self.conta), **cosa})))

    def codice(self):
        app = self.sportello.stato.get("nuova") or self.sportello.stato["app"]
        return si.codice(self.sportello._segreto(app), int(self.adesso // 30))

    def titolare(self):
        """Fa quello che farebbe lui: il primo codice, poi il tocco, uno sbagliato e uno giusto."""
        stato, io = self.sportello.stato, {"from": {"id": IO}, "chat": {"type": "private"}}
        if stato.get("nuova"):
            self.adesso += 30
            self.al_bot(message={**io, "text": self.codice()})
        elif stato.get("richiesta") and not stato["richiesta"]["firma"]:
            self.adesso += 60
            self.al_bot(callback_query={"id": "1", "from": {"id": IO}, "data": f"si:{stato['richiesta']['id']}"})
            self.al_bot(message={**io, "text": "000000"})
            self.al_bot(message={**io, "text": self.codice()})

    def detto(self):
        return "\n".join(self.stampato)


class Scena(unittest.TestCase):
    def setUp(self):
        self.rete = Rete()
        self.rete.ogni_attesa = lambda: self.rete.sportello and self.rete.titolare()

        self.addCleanup(self.rete.cartella.cleanup)

    def lancia(self, fai=None):
        return ins.main(self.rete.attrezzi(), fai)

    def si_ferma(self, frase, niente=True):
        self.assertEqual(self.lancia(), 1)
        self.assertIn(frase, self.rete.detto())
        if niente:
            self.assertIsNone(self.rete.sportello, "non si carica niente prima di aver guardato tutto")


class DallInizioAllaFine(Scena):
    def test_si_accende_e_la_prova_riesce(self):
        self.rete.dorme = 2
        self.assertEqual(self.lancia(), 0, self.rete.detto())
        detto = self.rete.detto()
        self.assertIn("Prova riuscita", detto)
        pubblica = re.search(r"chiave pubblica dei sì: (\S+)", detto)[1]
        privata = serialization.load_der_private_key(base64.b64decode(self.rete.sportello.chiavi.firma), None)
        self.assertEqual(base64.b64decode(pubblica), privata.public_key().public_bytes_raw())
        self.assertEqual(self.rete.sportello.chiavi.padrone, str(IO))
        gancio = next(scelte["json"] for _, dove, _, scelte in self.rete.chiamate if dove.endswith("/setWebhook"))
        self.assertEqual((gancio["url"], gancio["secret_token"]), (INDIRIZZO + "/telegram", self.rete.sportello.chiavi.parola_telegram))

    def test_niente_segreti_sullo_schermo(self):
        self.lancia()
        for nome, valore in vars(self.rete.sportello.chiavi).items():
            self.assertNotIn(valore, self.rete.detto(), nome)
        self.assertNotIn("cloud-chiave", self.rete.detto())
        self.assertNotIn(self.rete.sportello._segreto(self.rete.sportello.stato["app"]), self.rete.detto())

    def test_il_foglio_per_cloudflare(self):
        self.lancia()
        foglio = self.rete.foglio
        self.assertEqual((foglio["main_module"], foglio["compatibility_flags"]), ("portiere_si.py", ["python_workers"]))
        self.assertLess(foglio["compatibility_date"], "2026-04-21")
        self.assertEqual(foglio["migrations"], {"new_tag": "uno", "steps": [{"new_sqlite_classes": ["Ricordo"]}]})
        self.assertEqual({uno["name"].lower() for uno in foglio["bindings"]}, {"ricordo", *si.Chiavi.__dataclass_fields__})
        self.assertFalse(foglio["observability"]["enabled"])
        segreti = [uno["text"] for uno in foglio["bindings"] if uno["type"] == "secret_text"]
        self.assertEqual(len(set(segreti)), len(segreti))

    def test_rilanciato_non_rifa_la_memoria(self):
        self.rete.programmi = [{"id": ins.NOME, "migration_tag": "uno"}]
        self.assertEqual(self.lancia(), 0)
        self.assertNotIn("migrations", self.rete.foglio)

    def test_un_conto_nuovo_riceve_il_suo_indirizzo(self):
        self.rete.sotto = None
        with mock.patch.object(ins.secrets, "token_hex", return_value="0011223344"), mock.patch(f"{__name__}.INDIRIZZO", "https://si-per-main.casa-0011223344.workers.dev"):
            self.assertEqual(self.lancia(), 0, self.rete.detto())


class PrimaDiCaricare(Scena):
    def test_github_che_puo_scrivere_o_sbagliata(self):
        for codice in (422, 201, 404, 401):
            with self.subTest(codice):
                self.setUp()
                self.rete.scrive_github = codice
                self.si_ferma("solo leggere")

    def test_niente_da_approvare(self):
        self.rete.github.rami["sviluppo"] = next(numero for numero in self.rete.github.oggetti if numero == sha(
            f"Unisce la PR 9: Per: una cosa{self.rete.github.albero({'README.md': 'a'})}None"))
        self.si_ferma("non c'è niente di nuovo")

    def test_chiavi_che_non_sono_chiavi(self):
        for valore in ("", "due parole", "https://x", "è", "a\x07b"):
            with self.subTest(valore):
                self.setUp()
                self.rete.chiavi[0] = valore
                self.si_ferma("non sembra una chiave")

    def test_cloudflare_con_due_conti_o_che_rifiuta(self):
        self.rete.conti = [{"id": "a"}, {"id": "b"}]
        self.si_ferma("ne vede 2")
        self.setUp()
        self.rete.cloudflare = lambda *_: (403, {"success": False, "errors": [{"message": "no\nno"}]})
        self.si_ferma("Cloudflare dice di no (403): no no")
        self.setUp()
        self.rete.cloudflare = lambda *_: (502, None)
        self.si_ferma("Cloudflare dice di no (502).")

    def test_il_bot_degli_avvisi(self):
        self.rete.risposte = ["no"]
        self.si_ferma("serve un bot nuovo")
        self.assertFalse([1 for _, dove, *_ in self.rete.chiamate if dove.endswith("deleteWebhook")])

    def test_bot_sbagliato_o_nessun_numero(self):
        self.rete.telegram = lambda *_: (401, {"ok": False})
        self.si_ferma("Telegram dice di no (401)")
        self.setUp()
        self.rete.di = self.rete.stampato.append
        self.rete.arrivi = [self.rete.messaggio(1, 2002, "ciao")]
        self.si_ferma("non è arrivato il numero")

    def test_fermato_con_la_tastiera(self):
        with mock.patch.object(ins, "accendi", side_effect=KeyboardInterrupt):
            self.si_ferma("Fermato da te")


class DopoAverCaricato(Scena):
    def test_il_programma_non_si_sveglia(self):
        self.rete.dorme = 1000
        self.si_ferma("non risponde", niente=False)

    def test_la_rete_cade_mentre_si_aspetta(self):
        programma = ins.Programma(ins.Attrezzi(chiedi=mock.Mock(side_effect=ins.Fermo("x"))), INDIRIZZO, mock.Mock())
        self.assertIsNone(programma("/app", {}))

    def test_il_qr_scade_se_nessuno_scrive(self):
        self.rete.ogni_attesa = lambda: None
        self.si_ferma("il tempo per il QR è finito", niente=False)
        self.assertNotIn("Prova riuscita", self.rete.detto())

    def test_la_pagina_aperta_da_un_altro(self):
        def due_volte(indirizzo):
            urllib.request.urlopen(indirizzo).read()
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(indirizzo)
        self.rete.apre = due_volte
        self.rete.ogni_attesa = lambda: None
        self.si_ferma("aperta due volte", niente=False)

    def test_un_qr_gia_dato(self):
        with mock.patch.object(ins.Programma, "__call__", side_effect=[{"stato": "spenta"}, {"stato": "aspetta"}]):
            self.si_ferma("non mi ha dato il QR", niente=False)

    def test_la_prova(self):
        for risposte, frase in (([{"stato": "fermo"}], "fermato per un giorno"), ([None] * 400, "non è finita in tempo"),
                                ([{"stato": "si", "testo": '{"base": "x"}', "firma": ""}], "la firma non è quella")):
            with self.subTest(frase), self.assertRaisesRegex(ins.Fermo, frase):
                ins.prova(self.rete.attrezzi(), mock.Mock(side_effect=risposte), "a" * 40, b"\0" * 32)


class CambioApp(Scena):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.lancia(), 0, self.rete.detto())
        self.prima = self.rete.sportello.stato["app"]
        self.rete.risposte = [""]
        self.rete.stampato.clear()

    def permesso(self):
        self.rete.adesso += 60
        io = {"from": {"id": IO}, "chat": {"type": "private"}}
        self.rete.al_bot(message={**io, "text": si.CAMBIA})
        self.rete.al_bot(message={**io, "text": self.rete.codice()})

    def test_il_foglio_lo_legge_solo_lui(self):
        foglio = self.rete.foglio_mac
        self.assertEqual((foglio.stat().st_mode & 0o777, foglio.parent.stat().st_mode & 0o777), (0o600, 0o700))
        self.assertEqual(json.loads(foglio.read_text(encoding="utf-8")), {"indirizzo": INDIRIZZO, "parola": self.rete.sportello.chiavi.parola_mac})
        self.assertEqual(list(foglio.parent.iterdir()), [foglio])

    def test_l_app_nuova(self):
        self.permesso()
        self.assertEqual(self.lancia(ins.cambia), 0, self.rete.detto())
        self.assertNotEqual(self.rete.sportello.stato["app"], self.prima)
        self.assertEqual(len(self.rete.aperte), 2)
        self.assertEqual([titolo for titolo, _ in self.rete.avvisi], ["Riuscito: cambiata l'app dei codici"])

    def test_senza_il_permesso_del_bot(self):
        self.assertEqual(self.lancia(ins.cambia), 1)
        self.assertIn(f"prima tocca «{si.CAMBIA}»", self.rete.detto())
        self.assertEqual((len(self.rete.aperte), self.rete.avvisi), (1, []))

    def test_se_scade_non_dice_che_e_fatta(self):
        self.permesso()
        self.rete.ogni_attesa = lambda: None
        self.assertEqual(self.lancia(ins.cambia), 1)
        self.assertIn("il tempo per il QR è finito", self.rete.detto())
        self.assertEqual((self.rete.sportello.stato["app"], self.rete.avvisi), (self.prima, []))

    def test_da_un_altro_computer(self):
        for testo in (None, "{}", "[]", "non è json"):
            with self.subTest(testo):
                self.rete.foglio_mac.unlink(missing_ok=True)
                if testo:
                    self.rete.foglio_mac.write_text(testo, encoding="utf-8")
                self.assertEqual(self.lancia(ins.cambia), 1)
                self.assertIn("questo computer non è quello", self.rete.detto())

    def test_la_parola_cambia_chiama_il_cambio(self):
        with mock.patch.object(sys, "argv", ["x", "cambia"]), mock.patch.object(Path, "home", return_value=Path(self.rete.cartella.name)), \
                mock.patch("builtins.print") as detto, self.assertRaises(SystemExit) as fine:
            runpy.run_path(ins.__file__, run_name="__main__")
        self.assertEqual(fine.exception.code, 1)
        self.assertIn("questo computer non è quello", detto.call_args.args[0])


class LaPagina(unittest.TestCase):
    def setUp(self):
        self.pagina = ins.Pagina("otpauth://totp/Casa:main?secret=ABCD&issuer=Casa", ["R-AAAA", "R-BBBB"])
        self.addCleanup(self.pagina.servizio.server_close)
        self.addCleanup(self.pagina.servizio.shutdown)

    def chiede(self, strada="", **testate):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.pagina.indirizzo + strada, headers=testate)) as risposta:
                return risposta.status, risposta.headers, risposta.read().decode()
        except urllib.error.HTTPError as errore:
            with errore:
                return errore.code, errore.headers, errore.read().decode()

    def test_si_vede_una_volta_sola(self):
        codice, testate, testo = self.chiede()
        self.assertEqual((codice, testate["Cache-Control"]), (200, "no-store"))
        self.assertIn("default-src 'none'", testate["Content-Security-Policy"])
        for pezzo in ("<svg", "<code>ABCD</code>", "R-AAAA", "R-BBBB"):
            self.assertIn(pezzo, testo)
        codice, _, testo = self.chiede()
        self.assertEqual((codice, "ABCD" in testo), (410, False))

    def test_scaduta(self):
        self.pagina.stato = "scaduta"
        self.assertEqual(self.chiede()[0], 410)
        self.assertEqual(self.chiede("/stato")[2], "scaduta")

    def test_solo_da_questo_computer_e_con_il_suo_indirizzo(self):
        self.assertEqual(self.pagina.servizio.server_address[0], "127.0.0.1")
        self.assertEqual(self.chiede(Host="sito-finto.example")[0], 404)
        self.assertEqual(self.chiede("x")[0], 404)
        self.assertEqual(self.pagina.viste, 0)


class IlQr(unittest.TestCase):
    def test_uguale_a_quello_di_un_altro_programma(self):
        """L'impronta è quella dello stesso QR fatto con la libreria `qrcode`; 300 QR a caso riletti con `zxing` (1/1/2027)."""
        testo = "otpauth://totp/Casa:main?secret=" + "A" * 52 + "&issuer=Casa&algorithm=SHA256&digits=6&period=30"
        disegno = bytes(quadretto for riga in qr.quadretti(testo) for quadretto in riga)
        self.assertEqual(hashlib.sha256(disegno).hexdigest(), "9936b21af516e4dc730b0921d7af2b858764449d357b7fc47f152d7f10f17e41")

    def test_troppo_lungo(self):
        with self.assertRaises(ValueError):
            qr.quadretti("a" * (qr.LUNGO + 1))


class LaRete(unittest.TestCase):
    def test_le_risposte(self):
        risposta = mock.Mock(status_code=200, json=mock.Mock(side_effect=[{"a": 1}, ValueError]))
        with mock.patch.object(requests, "request", return_value=risposta) as chiede:
            self.assertEqual(ins.chiedi_vero("GET", "https://x"), (200, {"a": 1}))
            self.assertEqual(ins.chiedi_vero("GET", "https://x"), (200, None))
        self.assertIs(chiede.call_args.kwargs["allow_redirects"], False)

    def test_il_foglio_netrc_non_cambia_la_chiave(self):
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella, "netrc")
            foglio.write_text("default login altro password altra\n", encoding="utf-8")
            with mock.patch.dict(os.environ, NETRC=str(foglio)), mock.patch.object(requests.Session, "send", side_effect=requests.ConnectionError) as manda, \
                    self.assertRaises(ins.Fermo):
                ins.chiedi_vero("GET", "https://x.example", {"Authorization": "Bearer mia"})
        self.assertEqual(manda.call_args.args[0].headers["Authorization"], "Bearer mia")

    def test_un_guasto_non_racconta_la_chiave(self):
        with mock.patch.object(requests, "request", side_effect=requests.ConnectionError("https://x/bot9:segreta/")), \
                self.assertRaises(ins.Fermo) as errore:
            ins.chiedi_vero("GET", "https://x/bot9:segreta/")
        self.assertNotIn("segreta", str(errore.exception))
        self.assertTrue(errore.exception.__suppress_context__)

    def test_la_riga_parte_da_sola(self):
        with mock.patch("getpass.getpass", side_effect=EOFError), mock.patch("builtins.print"), self.assertRaises(SystemExit) as fine:
            runpy.run_path(ins.__file__, run_name="__main__")
        self.assertEqual(fine.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
