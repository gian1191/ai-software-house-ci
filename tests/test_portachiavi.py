"""Il portachiavi della macchina Oracle (ordine O39): ogni riparo ha la sua prova, sempre con chiavi finte."""
from __future__ import annotations

import contextlib
import dataclasses
import http.server
import io
import json
import os
import re
import runpy
import shutil
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tools import portachiavi as pk

PAROLA = "cinque parole messe a caso qui"
FINTA = "chiave-" + "finta-modelli-0001"
BOT, CHAT = "bot-" + "finto-0002", "777"
MADRE = "chiave-" + "finta-per-i-gettoni"
APRE = "a1" * 32
CASA = 1002
ADESSO = 1_800_000_000.0


class Rete:
    """La rete finta: segna ogni richiesta e risponde come le si dice."""

    def __init__(self):
        self.viste: list[tuple] = []
        self.risposte: dict[str, object] = {}
        self.padroni: list[int | None] = []  # chi deve tenere aperta la porta chiamata (O51)

    def __call__(self, metodo, indirizzo, testate, corpo, attesa, padrone=None):
        self.padroni.append(padrone)
        self.viste.append((metodo, indirizzo, testate, corpo))
        for pezzo, risposta in self.risposte.items():
            if pezzo in indirizzo:
                if isinstance(risposta, Exception):
                    raise risposta
                return risposta
        return pk.Risposta(204 if metodo == "DELETE" else 200, {}, b"{}")

    def avvisi(self) -> list[str]:
        return [json.loads(c)["text"] for _, i, _, c in self.viste if "telegram" in i]


def _gettone(minuti: float = 60, valore: str = "gettone-finto") -> pk.Risposta:
    fine = datetime.fromtimestamp(ADESSO + minuti * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return pk.Risposta(201, {}, json.dumps({"token": valore, "expires_at": fine}).encode())


def _utente(_nome):
    """L'utente della casa come lo direbbe il sistema."""
    return types.SimpleNamespace(pw_uid=4321, pw_dir="/srv/la-casa")


def _domanda(p, segno, modello="modello-a", percorso="/modelli/chat/completions", metodo="POST", **altro):
    return p.inoltra(metodo, percorso, segno, json.dumps({"model": modello, "messages": [], **altro}).encode())


def _con(banco, **voci) -> pk.Portachiavi:
    regole = pk.Regole(**(banco.p.regole.__dict__ | voci))
    p = pk.Portachiavi(banco.dati, regole, banco.rete, lambda: banco.ora[0], banco.righe.append)
    p.apri(PAROLA)
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.cambia(pk, "FORZA", 16)  # la parola costa poco: la prova resta veloce

    def cambia(self, dove, nome, valore):
        pezza = mock.patch.object(dove, nome, valore)
        pezza.start()
        self.addCleanup(pezza.stop)

    def tetto(self, base, quanto):
        voce = pk.SERVIZI["modelli"]
        pezza = mock.patch.dict(pk.SERVIZI, {"modelli": dataclasses.replace(voce, base=base or voce.base, tetto=quanto)})
        pezza.start()
        self.addCleanup(pezza.stop)

    def cartella(self) -> Path:
        """Una cartella dal nome corto: il nome di una porta non può essere lungo, sul Mac ancora meno."""
        cartella = Path(tempfile.mkdtemp(prefix="pk"))
        self.addCleanup(shutil.rmtree, cartella)
        return cartella

    def ascolta(self) -> io.StringIO:
        """Da qui in poi quello che i comandi scrivono, risposte ed errori insieme."""
        scritto = io.StringIO()
        self.cambia(pk.sys, "stdout", scritto)
        self.cambia(pk.sys, "stderr", scritto)
        return scritto

    def no(self, pezzo=""):
        return self.assertRaisesRegex(pk.Rifiuto, pezzo)

    def dati(self) -> Path:
        cartella = self.cartella()
        cassaforte = pk.Cassaforte(cartella)
        cassaforte.crea(PAROLA)
        maestra = cassaforte.apri(PAROLA)
        for nome, valore in {"modelli": FINTA, "avvisi": f"{BOT} {CHAT}", "github-copia": MADRE, pk.APRE_FREELLMAPI: APRE}.items():
            cassaforte.metti(maestra, nome, valore)
        return cartella

    def banco(self):
        """Un portachiavi aperto, con rete e orologio finti."""
        dati, ora, righe, rete = self.dati(), [ADESSO], [], Rete()
        regole = pk.Regole(CASA, frozenset({"modello-a", "modello-b"}), gettoni="https://gettoni.example/fai")
        p = pk.Portachiavi(dati, regole, rete, lambda: ora[0], righe.append)
        p.apri(PAROLA)
        return types.SimpleNamespace(p=p, ora=ora, righe=righe, rete=rete, dati=dati)

    def servizio(self) -> list:
        """Un FreeLLMAPI finto su questo computer: dà l'elenco delle domande che riceve."""
        viste = []

        class Finto(http.server.BaseHTTPRequestHandler):
            def _fai(self):
                viste.append((self.path, self.headers["Authorization"], self.rfile.read(int(self.headers["Content-Length"] or 0))))
                self.send_response(302 if self.path.endswith("providers") else 200)
                self.send_header("Location", "http://altrove.example/")
                self.send_header("Set-Cookie", "segreto")
                self.send_header("X-Routed-Via", "groq/x")
                self.end_headers()
                self.wfile.write(b"ciao")

            do_GET = do_POST = _fai  # noqa: N815

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Finto)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.tetto(f"http://127.0.0.1:{server.server_address[1]}/v1", 9)
        self.cambia(pk, "chi_ascolta", lambda _porta: {(0, "1")})  # come se l'avesse aperto Docker
        return viste


def _http(porta, percorso, segno, corpo=None, **testate):
    richiesta = urllib.request.Request(f"http://127.0.0.1:{porta}{percorso}", data=corpo, headers={"Authorization": f"Bearer {segno}", **testate})
    apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with apri.open(richiesta, timeout=10) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as errore:
        with errore:
            return errore.code, errore.read(), dict(errore.headers)


class CassaforteTest(Base):
    """La cassaforte."""

    def test_sul_disco_nessuna_chiave_e_nessuna_parola(self):
        dati = self.dati()
        scritto = b"".join(f.read_bytes() for f in dati.rglob("*") if f.is_file())
        for segreto in (FINTA, BOT, MADRE, APRE, PAROLA):
            self.assertTrue(segreto.encode() not in scritto)
            self.assertTrue(pk._b64(segreto.encode()).rstrip("=").encode() not in scritto)
        self.assertEqual((dati / pk.CASSAFORTE).stat().st_mode & 0o077, 0)

    def test_la_parola_costa_cara_a_chi_prova(self):
        mock.patch.stopall()
        self.assertTrue(pk.FORZA >= 2 ** 17)

    def test_scritta_con_sudo_resta_del_portachiavi(self):
        """Titolare scrive da root, ma il file deve poterlo leggere l'utente del portachiavi, padrone della cartella."""
        dati, dato = self.dati(), []
        self.cambia(pk.os, "geteuid", lambda: 0)
        self.cambia(pk.os, "fchown", lambda _numero, uid, gid: dato.append((uid, gid)))
        pk.Cassaforte(dati).togli("modelli")
        self.assertEqual(dato, [(dati.stat().st_uid, dati.stat().st_gid)])

    def test_parola_sbagliata_non_apre(self):
        dati = self.dati()
        with self.no("parola sbagliata"):
            pk.Cassaforte(dati).apri(PAROLA + "x")

    def test_parola_corta_e_cassaforte_gia_fatta(self):
        dati = self.dati()
        cartella = self.cartella()
        with self.no("troppo corta"):
            pk.Cassaforte(cartella).crea("corta")
        with self.no("c'è già"):
            pk.Cassaforte(dati).crea(PAROLA)

    def test_chi_ritocca_il_file_rompe_il_sigillo(self):
        for cambia in [
        lambda c: c.update({"avvisi": c["modelli"]}),              # il valore di una chiave messo al posto di un'altra
        lambda c: c["modelli"].update({"scade": "2999-01-01"}),    # la scadenza spostata
        lambda c: c["modelli"].update({"dato": "AAAA"}),
    ]:
            with self.subTest(cambia=str(cambia)):
                dati = self.dati()
                foglio = dati / pk.CASSAFORTE
                dato = json.loads(foglio.read_text())
                cambia(dato["chiavi"])
                foglio.write_text(json.dumps(dato))
                cassaforte = pk.Cassaforte(dati)
                maestra = cassaforte.apri(PAROLA)
                with self.no("non si apre"):
                    for nome in ("modelli", "avvisi"):
                        cassaforte.valore(maestra, nome)

    def test_cassaforte_rovinata(self):
        for testo in ["", "[]", "{}", '{"chiavi": [], "sale": "", "prova": {}}']:
            with self.subTest(testo=str(testo)):
                dati = self.dati()
                (dati / pk.CASSAFORTE).write_text(testo)
                with self.no("rovinata"):
                    pk.Cassaforte(dati).elenco()

    def test_cassaforte_che_manca_nomi_e_valori_sbagliati(self):
        dati = self.dati()
        cartella = self.cartella()
        with self.no("non c'è ancora"):
            pk.Cassaforte(cartella).elenco()
        cassaforte = pk.Cassaforte(dati)
        maestra = cassaforte.apri(PAROLA)
        with self.no("sconosciuto"):
            cassaforte.metti(maestra, "chiave-del-portiere", "x")
        with self.no("vuoto"):
            cassaforte.metti(maestra, "modelli", "due\nrighe")
        with self.no():
            cassaforte.metti(b"0" * 32, "modelli", "x")
        cassaforte.togli("modelli")
        with self.no("non c'è"):
            cassaforte.togli("modelli")
        with self.no("non c'è ancora"):
            cassaforte.valore(maestra, "modelli")

    def test_chiave_scaduta_non_si_usa(self):
        dati = self.dati()
        cassaforte = pk.Cassaforte(dati)
        maestra = cassaforte.apri(PAROLA)
        cassaforte.metti(maestra, "modelli", FINTA, "2020-01-01")
        with self.no("scaduta"):
            cassaforte.valore(maestra, "modelli")


class RegoleTest(Base):
    """Le regole."""

    def test_regole_sbagliate_non_si_parte(self):
        for testo in ["", "{}", "[]", '{"uid_casa": 0}', '{"uid_casa": true}', '{"uid_casa": 5, "nuova": 1}',
                                       '{"uid_casa": 5, "modelli": "abc"}', '{"uid_casa": 5, "modelli": [1]}',
                                       '{"uid_casa": 5, "gettoni": "http://in-chiaro.example"}']:
            with self.subTest(testo=str(testo)):
                cartella = self.cartella()
                foglio = cartella / "regole.json"
                foglio.write_text(testo)
                with self.no():
                    pk.leggi_regole(foglio)

    def test_le_regole_che_installa_sono_buone(self):
        foglio = self.cartella() / "regole.json"
        foglio.write_text(pk.fogli_per(_utente)[1][str(pk.REGOLE)])
        regole = pk.leggi_regole(foglio)
        self.assertEqual((regole.uid_casa, regole.interruttore), (4321, "/srv/la-casa/Ai-Software-House/runs/ferma-tutto.txt"))


class BigliettiTest(Base):
    """Biglietti."""

    def test_domanda_buona_la_chiave_la_mette_il_portachiavi(self):
        banco = self.banco()
        risposta = _domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a"))
        metodo, indirizzo, testate, _ = banco.rete.viste[-1]
        self.assertTrue(risposta.codice == 200 and (metodo, indirizzo) == ("POST", "http://127.0.0.1:3001/v1/chat/completions"))
        self.assertEqual(testate["Authorization"], f"Bearer {FINTA}")
        self.assertTrue(not any(FINTA in riga for riga in banco.righe))

    def test_biglietto_vale_una_volta_sola(self):
        banco = self.banco()
        segno = banco.p.biglietto("modelli", "domanda", "modello-a")
        _domanda(banco.p, segno)
        with self.no("già usato"):
            _domanda(banco.p, segno)
        self.assertEqual(len(banco.rete.viste), 1)

    def test_biglietto_scaduto(self):
        banco = self.banco()
        segno = banco.p.biglietto("modelli", "domanda", "modello-a")
        banco.ora[0] += pk.VITA_BIGLIETTO
        with self.no("scaduto"):
            _domanda(banco.p, segno)

    def test_biglietto_per_un_altra_cosa_si_rifiuta_e_si_brucia(self):
        for uso in [{"modello": "modello-b"}, {"percorso": "/modelli/images/generations"}, {"metodo": "GET"},
                                     {"percorso": "/modelli/chat/completions?x=1"}, {"percorso": "/avvisi/sendMessage"},
                                     {"models": ["modello-b"]}]:
            with self.subTest(uso=str(uso)):
                banco = self.banco()
                segno = banco.p.biglietto("modelli", "domanda", "modello-a")
                with self.no():
                    _domanda(banco.p, segno, **uso)
                with self.no("già usato"):
                    _domanda(banco.p, segno)
                self.assertTrue(not banco.rete.viste)

    def test_corpo_scritto_male(self):
        for corpo in [b"", b"[]", b"{"]:
            with self.subTest(corpo=str(corpo)):
                banco = self.banco()
                with self.no("scritta male"):
                    banco.p.inoltra("POST", "/modelli/chat/completions", banco.p.biglietto("modelli", "domanda", "modello-a"), corpo)

    def test_fuori_elenco_niente_biglietto(self):
        for richiesta in [("altro", "domanda"), ("modelli", "cancella"), ("modelli", "domanda", "modello-z"),
                                           ("modelli", "domanda"), ("modelli", "elenco", "modello-a"), ("github-copia", "domanda")]:
            with self.subTest(richiesta=str(richiesta)):
                banco = self.banco()
                with self.no():
                    banco.p.biglietto(*richiesta)

    def test_leggere_l_elenco_e_troppi_biglietti(self):
        banco = self.banco()
        self.assertEqual(banco.p.inoltra("GET", "/modelli/models", banco.p.biglietto("modelli", "elenco"), b"").codice, 200)
        self.assertTrue(banco.rete.viste[-1][3] is None)
        for _ in range(pk.BIGLIETTI_VIVI):
            banco.p.biglietto("modelli", "elenco")
        with self.no("troppi biglietti"):
            banco.p.biglietto("modelli", "elenco")
        banco.ora[0] += pk.VITA_BIGLIETTO
        self.assertTrue(banco.p.biglietto("modelli", "elenco"))

    def test_la_chat_degli_avvisi_non_la_sceglie_chi_chiede(self):
        banco = self.banco()
        banco.p.inoltra("POST", "/avvisi/sendMessage", banco.p.biglietto("avvisi", "avviso"), b'{"text": "ciao", "chat_id": "altra"}')
        _, indirizzo, _, corpo = banco.rete.viste[-1]
        self.assertEqual(indirizzo, f"https://api.telegram.org/bot{BOT}/sendMessage")
        self.assertEqual(json.loads(corpo), {"chat_id": CHAT, "text": "ciao"})

    def test_la_chiave_ripetuta_nella_risposta_non_arriva(self):
        banco = self.banco()
        banco.rete.risposte["3001"] = pk.Risposta(401, {"X-Routed-Via": f"x {FINTA}"}, f"chiave {FINTA} sbagliata".encode())
        risposta = _domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a"))
        self.assertEqual(risposta, pk.Risposta(401, {"X-Routed-Via": "x ***"}, b"chiave *** sbagliata"))

    def test_servizio_che_non_risponde(self):
        banco = self.banco()
        banco.rete.risposte["3001"] = OSError(FINTA)
        self.assertEqual(_domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a")).codice, 502)
        self.assertTrue(not any(FINTA in riga for riga in banco.righe))


class TettiTest(Base):
    """Tetti e avvisi."""

    def test_oltre_il_tetto_stop_e_un_avviso_solo_anche_dopo_un_riavvio(self):
        banco = self.banco()
        self.tetto(None, 2)
        for _ in range(2):
            _domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a"))
        for p in (banco.p, banco.p, _con(banco)):
            with self.no("tetto"):
                _domanda(p, p.biglietto("modelli", "domanda", "modello-a"))
        self.assertTrue(len(banco.rete.avvisi()) == 1 and "modelli" in banco.rete.avvisi()[0])
        self.assertEqual(sum("3001" in v[1] for v in banco.rete.viste), 2)
        banco.ora[0] += 86400
        self.assertEqual(_domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a")).codice, 200)

    def test_foglio_dei_conti_rovinato_vale_fermo(self):
        for testo in ["", "[]", '{"giorno": 3}', "{}"]:
            with self.subTest(testo=str(testo)):
                banco = self.banco()
                (banco.dati / pk.CONTI).write_text(testo)
                with self.no("rovinato"):
                    _domanda(banco.p, banco.p.biglietto("modelli", "domanda", "modello-a"))
                self.assertTrue(not banco.rete.viste)
                self.assertTrue("rovinato" in banco.p.stato()["fermo"])

    def test_tanti_rifiuti_un_avviso_solo(self):
        banco = self.banco()
        for _ in range(pk.RIFIUTI_STRANI * 2):
            self.assertTrue("no" in banco.p.rispondi({"cosa": "ruba"}, CASA))
        self.assertTrue(len(banco.rete.avvisi()) == 1 and "strano" in banco.rete.avvisi()[0])

    def test_rifiuti_lontani_non_sono_strani(self):
        banco = self.banco()
        for _ in range(pk.RIFIUTI_STRANI * 2):
            banco.p.rifiutato("prova")
            banco.ora[0] += pk.FINESTRA
        self.assertTrue(not banco.rete.avvisi())

    def test_avviso_non_preso_si_riprova(self):
        banco = self.banco()
        banco.rete.risposte["telegram"] = pk.Risposta(500, {}, b"")
        banco.p.avvisa("prova", "uno")
        banco.rete.risposte["telegram"] = OSError()
        banco.p.avvisa("prova", "due")
        del banco.rete.risposte["telegram"]
        banco.p.avvisa("prova", "tre")
        banco.p.avvisa("prova", "quattro")
        self.assertEqual([a.splitlines()[-1] for a in banco.rete.avvisi()], ["uno", "due", "tre"])


class GettoniTest(Base):
    """Gettoni di GitHub."""

    def test_gettone_si_prende_si_usa_e_si_spegne(self):
        banco = self.banco()
        banco.rete.risposte["gettoni.example"] = _gettone()
        dato = banco.p.gettone("github-copia")
        self.assertEqual(dato["gettone"], "gettone-finto")
        self.assertEqual(banco.rete.viste[-1][2]["Authorization"], f"Bearer {MADRE}")
        self.assertEqual(banco.p.stato()["gettoni"][0]["nome"], "github-copia")
        self.assertEqual(banco.p.rendi(dato["segno"]), "gettone spento")
        metodo, indirizzo, testate, _ = banco.rete.viste[-1]
        self.assertEqual((metodo, indirizzo, testate["Authorization"]), ("DELETE", pk.GITHUB, "Bearer gettone-finto"))
        with self.no("già restituito"):
            banco.p.rendi(dato["segno"])

    def test_chi_fa_i_gettoni_non_va_la_casa_si_ferma_e_avvisa_una_volta(self):
        for risposta in [_gettone(1), _gettone(300), _gettone(valore=""), pk.Risposta(500, {}, b""),
                                          pk.Risposta(200, {}, b"[]"), pk.Risposta(200, {}, b"x"), OSError()]:
            with self.subTest(risposta=str(risposta)):
                banco = self.banco()
                banco.rete.risposte["gettoni.example"] = risposta
                for _ in range(2):
                    with self.no("non risponde bene"):
                        banco.p.gettone("github-copia")
                self.assertEqual(len(banco.rete.avvisi()), 1)

    def test_gettone_fuori_elenco_senza_indirizzo_e_troppi(self):
        banco = self.banco()
        with self.no("fuori elenco"):
            banco.p.gettone("modelli")
        with self.no("nessuno fa"):
            _con(banco, gettoni="").gettone("github-copia")
        banco.rete.risposte["gettoni.example"] = _gettone()
        for _ in range(pk.GETTONI_VIVI):
            banco.p.gettone("github-copia")
        with self.no("troppi gettoni"):
            banco.p.gettone("github-copia")
        banco.ora[0] += 3600  # scaduti: non contano più, e ne arriva uno nuovo da solo
        banco.rete.risposte["gettoni.example"] = _gettone(119, "nuovo")
        self.assertEqual(banco.p.gettone("github-copia")["gettone"], "nuovo")

    def test_spente_mentre_arriva_il_gettone_non_esce(self):
        banco = self.banco()
        def rete(metodo, indirizzo, *resto):
            if "gettoni.example" in indirizzo:
                banco.p.spegni()
                return _gettone()
            return banco.rete(metodo, indirizzo, *resto)
        banco.p.rete = rete
        with self.no("spente"):
            banco.p.gettone("github-copia")
        self.assertEqual(banco.rete.viste[-1][0], "DELETE")


class SpegnereTest(Base):
    """Spegnere."""

    def test_spegni_ferma_tutto_anche_dopo_un_riavvio_e_solo_root_riaccende(self):
        banco = self.banco()
        banco.rete.risposte["gettoni.example"] = _gettone()
        segno = banco.p.biglietto("modelli", "domanda", "modello-a")
        banco.p.gettone("github-copia")
        self.assertEqual(banco.p.rispondi({"cosa": "spegni"}, CASA), {"ok": "chiavi spente."})
        self.assertTrue(banco.rete.viste[-1][0] == "DELETE" and banco.p._maestra is None)
        with self.no():
            _domanda(banco.p, segno)
        nuovo = pk.Portachiavi(banco.dati, banco.p.regole, banco.rete, registra=banco.righe.append)
        for p in (banco.p, nuovo):
            self.assertTrue("spente" in p.rispondi({"cosa": "apri", "parola": PAROLA}, 0)["no"])
        self.assertTrue("solo Titolare" in nuovo.rispondi({"cosa": "riaccendi"}, CASA)["no"])
        self.assertTrue("ok" in nuovo.rispondi({"cosa": "riaccendi"}, 0))
        self.assertTrue(nuovo.stato()["fermo"].startswith("le chiavi sono chiuse"))
        self.assertTrue("ok" in nuovo.rispondi({"cosa": "apri", "parola": PAROLA}, 0))
        self.assertTrue(nuovo.biglietto("modelli", "elenco"))

    def test_spegni_dice_quando_qualcosa_resta(self):
        banco = self.banco()
        banco.rete.risposte["gettoni.example"] = _gettone()
        banco.p.gettone("github-copia")
        banco.rete.risposte["api.github.com"] = OSError()

        def disco_pieno(*_):
            raise OSError
        self.cambia(pk, "_scrivi", disco_pieno)
        detto = banco.p.spegni()
        self.assertTrue("1 gettoni" in detto and "disco" in detto and banco.p._maestra is None)

    def test_dopo_un_riavvio_e_tutto_chiuso(self):
        banco = self.banco()
        nuovo = pk.Portachiavi(banco.dati, banco.p.regole, banco.rete, registra=banco.righe.append)
        for prova in (lambda: nuovo.biglietto("modelli", "elenco"), lambda: nuovo.gettone("github-copia"), nuovo.per_freellmapi):
            with self.no("scrivere la parola"):
                prova()

    def test_ferma_tutto_chiude_le_chiavi(self):
        banco = self.banco()
        cartella = self.cartella()
        runs = cartella / "runs"
        foglio = runs / "ferma-tutto.txt"
        runs.mkdir()
        p = _con(banco, interruttore=str(foglio))
        p.giro()
        foglio.write_text("acceso\n")
        p.giro()
        self.assertTrue(p.biglietto("modelli", "elenco"))
        foglio.write_text("spento dal telefono\n")
        with self.no("Ferma tutto"):
            p.biglietto("modelli", "elenco")
        p.giro()
        self.assertTrue(p._maestra is None)
        with self.no("Ferma tutto"):
            p.apri(PAROLA)
        foglio.write_bytes(b"\xff\xfe")
        self.assertTrue(p._casa_ferma())
        foglio.unlink()
        self.assertTrue(not p._casa_ferma())
        runs.rmdir()
        self.assertTrue(p._casa_ferma())


class FoglioBloccatoTest(Base):
    """Il foglio di «Ferma tutto» lo scrive la casa: quello che ci mette non deve tenere fermo il portachiavi."""

    def test_un_tubo_al_posto_del_foglio_vale_fermo_e_spegni_risponde(self):
        banco = self.banco()
        foglio = self.cartella() / "ferma-tutto.txt"
        p = _con(banco, interruttore=str(foglio))
        banco.rete.risposte["gettoni.example"] = _gettone()
        p.gettone("github-copia")

        def rete(metodo, indirizzo, *resto):
            if "gettoni.example" in indirizzo:
                os.mkfifo(foglio)  # arriva proprio mentre si aspetta un gettone
            return banco.rete(metodo, indirizzo, *resto)
        p.rete = rete
        fatte = []

        def prova():
            with self.no("Ferma tutto"):
                p.gettone("github-copia")
            p.giro()
            fatte.append(p.spegni())
        filo = threading.Thread(target=prova, daemon=True)
        filo.start()
        filo.join(10)
        self.assertEqual(fatte, ["chiavi spente."])
        self.assertIsNone(p._maestra)
        self.assertEqual(sum(v[0] == "DELETE" for v in banco.rete.viste), 2)

    def test_un_tubo_che_dice_acceso_vale_fermo(self):
        foglio = self.cartella() / "ferma-tutto.txt"
        os.mkfifo(foglio)
        numero = os.open(foglio, os.O_RDWR)
        self.addCleanup(os.close, numero)
        os.write(numero, b"acceso")
        self.assertTrue(pk.Portachiavi(self.dati(), pk.Regole(CASA, interruttore=str(foglio)))._casa_ferma())

    def test_un_foglio_enorme_vale_fermo(self):
        foglio = self.cartella() / "ferma-tutto.txt"
        foglio.write_text("x" * 100_000)
        self.assertTrue(pk.Portachiavi(self.dati(), pk.Regole(CASA, interruttore=str(foglio)))._casa_ferma())

    def test_spenta_proprio_adesso(self):
        p = self.banco().p
        self.cambia(p, "perche_fermo", lambda: "")
        p._maestra = None
        with self.no("chiuse"):
            p.biglietto("modelli", "elenco")


class AvvisoInSospesoTest(Base):
    """Un avviso che non parte non si perde."""

    def banco_con_esca(self):
        banco, esca = self.banco(), self.cartella() / "vecchie-chiavi.txt"
        esca.write_text("esca-finta")
        return banco, esca, _con(banco, esca=str(esca))

    def test_telegram_giu_poi_su(self):
        banco, esca, p = self.banco_con_esca()
        banco.rete.risposte["telegram"] = OSError()
        os.utime(esca, (5, 5))
        for _ in range(3):  # si riprova una volta al minuto, non a ogni giro
            p.giro()
        self.assertEqual(len(banco.rete.avvisi()), 2)
        banco.ora[0] += 60
        p.giro()
        self.assertEqual(len(banco.rete.avvisi()), 3)
        del banco.rete.risposte["telegram"]
        for _ in range(3):
            banco.ora[0] += 60
            p.giro()
        self.assertEqual(len(banco.rete.avvisi()), 4)

    def test_chiavi_chiuse_poi_aperte(self):
        banco, esca, _ = self.banco_con_esca()
        p = pk.Portachiavi(banco.dati, pk.Regole(CASA, esca=str(esca)), banco.rete, lambda: banco.ora[0], banco.righe.append)
        os.utime(esca, (5, 5))
        p.giro()
        self.assertEqual(banco.rete.avvisi(), [])
        p.apri(PAROLA)
        p.giro()
        p.giro()
        self.assertEqual(len(banco.rete.avvisi()), 1)
        self.assertIn("chiave finta", banco.rete.avvisi()[0])

    def test_due_avvisi_uguali_insieme_e_telegram_giu(self):
        """Il secondo vede il primo «già partito»; se poi il primo cade, l'avviso resta lo stesso in sospeso."""
        banco = self.banco()
        veri, primo = banco.p.rete, [True]

        def rete(*richiesta):
            if primo.pop() if primo else False:
                banco.p.avvisa("esca", "uguale")
                raise OSError
            return veri(*richiesta)
        banco.p.rete = rete
        banco.p.avvisa("esca", "uguale")
        banco.p.giro()
        self.assertEqual(len(banco.rete.avvisi()), 1)


class EscaTest(Base):
    """L'esca."""

    def test_chi_usa_la_chiave_finta_fa_partire_un_avviso(self):
        banco = self.banco()
        p = _con(banco, esca_impronta=pk.hashlib.sha256(b"esca-finta").hexdigest())
        for _ in range(2):
            with self.no():
                p.inoltra("GET", "/modelli/models", "esca-finta", b"")
        self.assertTrue(len(banco.rete.avvisi()) == 1 and "chiave finta" in banco.rete.avvisi()[0])

    def test_chi_apre_o_sposta_il_file_esca_fa_partire_un_avviso(self):
        for tocca in [lambda f: os.utime(f, (5, 5)), lambda f: f.unlink()]:
            with self.subTest(tocca=str(tocca)):
                banco = self.banco()
                cartella = self.cartella()
                esca = cartella / "vecchie-chiavi.txt"
                esca.write_text("esca-finta")
                p = _con(banco, esca=str(esca))
                p.giro()
                self.assertTrue(not banco.rete.avvisi())
                tocca(esca)
                p.giro()
                p.giro()
                self.assertEqual(len(banco.rete.avvisi()), 1)


class PortaTest(Base):
    """La porta."""

    def test_porta_domande_fuori_elenco(self):
        for domanda in [None, [], {"cosa": 3}, {}, {"cosa": "leggi", "nome": "modelli"}, {"cosa": "valore"}]:
            with self.subTest(domanda=str(domanda)):
                banco = self.banco()
                self.assertEqual(set(banco.p.rispondi(domanda, CASA)), {"no"})

    def test_un_altro_utente_non_ottiene_niente(self):
        for cosa in ["stato", "spegni", "biglietto", "gettone", "apri"]:
            with self.subTest(cosa=str(cosa)):
                banco = self.banco()
                self.assertEqual(banco.p.rispondi({"cosa": cosa}, 4242), {"no": "utente non ammesso"})

    def test_nessuna_risposta_ha_dentro_una_chiave(self):
        banco = self.banco()
        detto = json.dumps([banco.p.rispondi({"cosa": c, "nome": n, "servizio": n, "azione": "domanda", "modello": "modello-a"}, u)
                            for c in ("stato", "biglietto", "gettone", "rendi", "apri", "riaccendi", "spegni") for n in pk.NOMI for u in (CASA, 0)])
        self.assertTrue(not [s for s in (FINTA, BOT, MADRE, APRE, PAROLA) if s in detto + "".join(banco.righe)])

    def test_problema_del_disco(self):
        banco = self.banco()
        def rotto():
            raise PermissionError
        self.cambia(banco.p, "riaccendi", rotto)
        self.assertTrue("disco" in banco.p.rispondi({"cosa": "riaccendi"}, 0)["no"])


class DalVeroTest(Base):
    """Dal vero: porte, tubo e comandi, con un servizio finto su questo computer."""

    def test_giro_intero_dal_vero(self):
        scritto = self.ascolta()
        dati = self.dati()
        corta = self.cartella()
        servizio = self.servizio()
        self.cambia(pk, "OGNI", 0.02)
        porta, tubo, uid = corta / "p", corta / "t", [0]
        self.cambia(pk, "chi_chiama", lambda _linea: uid[0])
        p = pk.Portachiavi(dati, pk.Regole(CASA, frozenset({"modello-a"})))
        with pk.acceso(p, porta, 0, tubo) as numero:
            self.assertEqual(pk.main(["stato"], porta=porta), 0)
            self.assertTrue("FERMO" in scritto.getvalue())
            self.assertEqual(pk.main(["apri"], porta=porta, nascosto=lambda _: PAROLA), 0)
            self.assertEqual(tubo.stat().st_mode & 0o077, 0)
            self.assertEqual(tubo.read_text().strip(), APRE)  # come fa FreeLLMAPI
            uid[0] = CASA
            segno = pk.chiedi({"cosa": "biglietto", "servizio": "modelli", "azione": "domanda", "modello": "modello-a"}, porta)
            codice, corpo, testate = _http(numero, "/modelli/chat/completions", segno, b'{"model": "modello-a"}')
            self.assertTrue((codice, corpo, testate["X-Routed-Via"]) == (200, b"ciao", "groq/x") and "Set-Cookie" not in testate)
            self.assertEqual(servizio, [("/v1/chat/completions", f"Bearer {FINTA}", b'{"model": "modello-a"}')])
            self.assertEqual(_http(numero, "/modelli/chat/completions", segno, b'{"model": "modello-a"}')[0], 403)
            segno = pk.chiedi({"cosa": "biglietto", "servizio": "modelli", "azione": "fornitori"}, porta)
            self.assertEqual(_http(numero, "/modelli/providers", segno)[0], 302)  # il rimando non si segue
            for lungo in ("9999999999", str(pk.CORPO_MASSIMO + 1), "-1"):
                self.assertTrue(b"troppo grande" in _http(numero, "/modelli/models", "x", **{"Content-Length": lungo})[1])
            with pk.socket.socket(pk.socket.AF_UNIX) as linea:  # una domanda che non è scritta bene
                linea.connect(str(porta))
                linea.sendall(b"boh\n")
                self.assertTrue(b"scritta male" in linea.recv(1000))
            with self.no("solo Titolare"):
                pk.chiedi({"cosa": "apri", "parola": PAROLA}, porta)
            self.assertEqual(pk.main(["stato"], porta=porta), 0)
            self.assertTrue("Oggi: modelli 2" in scritto.getvalue())
            self.assertEqual(pk.main(["spegni"], porta=porta), 0)
            self.assertTrue(not pk.riempi_tubo(p, tubo))
        self.assertEqual(pk.main(["stato"], porta=porta), 1)
        self.assertTrue("non risponde" in scritto.getvalue() and FINTA not in scritto.getvalue())

    def test_il_sistema_dice_chi_chiama(self):
        corta = self.cartella()
        a, b = pk.socket.socketpair()
        with a, b:
            self.assertTrue(pk.chi_chiama(a) == (os.getuid() if hasattr(pk.socket, "SO_PEERCRED") else -1))

    def test_senza_il_sistema_nessuno_e_ammesso(self):
        vero = pk.socket
        self.cambia(pk, "socket", types.SimpleNamespace(SOL_SOCKET=vero.SOL_SOCKET))
        a, b = vero.socketpair()
        with a, b:
            self.assertEqual(pk.chi_chiama(a), -1)

    def test_tubo_chiave_mancante_e_tetto(self):
        banco = self.banco()
        corta = self.cartella()
        tubo = corta / "t"
        os.mkfifo(tubo)
        self.assertTrue(not pk.riempi_tubo(banco.p, tubo))  # nessuno aspetta
        lettore = os.open(tubo, os.O_RDONLY | os.O_NONBLOCK)
        try:
            for _ in range(pk.TETTO_TUBO):
                self.assertTrue(pk.riempi_tubo(banco.p, tubo))
            self.assertTrue(not pk.riempi_tubo(banco.p, tubo))
        finally:
            os.close(lettore)

    def test_a_chiavi_chiuse_freellmapi_resta_in_attesa(self):
        """Se il tubo si aprisse e si chiudesse a vuoto, FreeLLMAPI partirebbe senza chiave invece di aspettare."""
        dati = self.dati()
        corta = self.cartella()
        p = pk.Portachiavi(dati, pk.Regole(CASA), registra=lambda _: None)
        tubo = corta / "t"
        os.mkfifo(tubo)
        lette: list[str] = []
        filo = threading.Thread(target=lambda: lette.append(tubo.read_text()), daemon=True)
        filo.start()
        filo.join(0.2)
        self.assertTrue(not pk.riempi_tubo(p, tubo))
        filo.join(0.2)
        self.assertTrue(filo.is_alive() and not lette)
        p.apri(PAROLA)
        self.assertTrue(pk.riempi_tubo(p, tubo))
        filo.join(10)
        self.assertEqual(lette, [APRE + "\n"])

    def test_risposta_troppo_grande(self):
        servizio = self.servizio()
        self.cambia(pk, "CORPO_MASSIMO", 3)
        with self.assertRaisesRegex(OSError, "grande"):
            pk.chiama("GET", pk.SERVIZI["modelli"].base + "/models?a=1", {}, None, 5)
        self.assertEqual(servizio[0][0], "/v1/models?a=1")

    def test_errore_del_disco_e_guardia_che_cade(self):
        banco = self.banco()
        corta = self.cartella()
        self.cambia(pk, "OGNI", 0.01)
        caduta = threading.Event()

        def cade(*_):
            caduta.set()
            raise OSError
        self.cambia(banco.p, "inoltra", cade)
        self.cambia(banco.p, "giro", cade)
        with pk.acceso(banco.p, corta / "p", 0, None) as numero:
            self.assertTrue(caduta.wait(10))
            self.assertEqual(_http(numero, "/modelli/models", "x")[0], 503)
        self.assertTrue(any("guardia caduto" in riga for riga in banco.righe))

    def test_gettone_per_un_lavoro_si_spegne_anche_se_il_lavoro_cade(self):
        viste = []

        def chiedi(domanda, _porta):
            viste.append(domanda)
            if domanda["cosa"] == "rendi":
                raise pk.Rifiuto("spento")
            return {"gettone": "g", "segno": "s"}
        self.cambia(pk, "chiedi", chiedi)
        with self.assertRaises(KeyError), pk.gettone_per_un_lavoro("github-copia") as valore:
            self.assertEqual(valore, "g")
            raise KeyError
        self.assertEqual(viste[-1], {"cosa": "rendi", "segno": "s"})

    def test_comandi_di_titolare(self):
        scritto = self.ascolta()
        cartella = self.cartella()
        risposte = iter([PAROLA, PAROLA, PAROLA, FINTA, PAROLA, "diversa"])

        def comando(*parole):
            esito = pk.main(list(parole), dati=cartella, porta=cartella / "manca", nascosto=lambda _: next(risposte))
            testo = scritto.getvalue()
            self.assertFalse(FINTA in testo or PAROLA in testo)
            scritto.seek(0)
            scritto.truncate()
            return esito, testo
        self.assertEqual(comando("crea")[0], 0)
        self.assertEqual(comando("metti", "modelli", "--scade", "domani")[0], 1)
        self.assertEqual(comando("metti", "modelli", "--scade", "2999-12-31")[0], 0)
        self.assertEqual(pk.Cassaforte(cartella).elenco()[0]["scade"], "2999-12-31")
        self.assertEqual(comando("togli", "modelli")[0], 0)
        self.assertTrue("non sono uguali" in comando("crea")[1])
        self.assertTrue("uso:" in comando("boh")[1])
        self.cambia(pk.fogli_per, "__defaults__", (_utente,))
        self.assertTrue("MemorySwapMax=0" in comando("fogli")[1])

    def test_si_lancia_come_programma(self):
        scritto = self.ascolta()
        self.cambia(pk.sys, "argv", ["portachiavi.py", "boh"])
        with self.assertRaises(SystemExit) as uscita:
            runpy.run_path(pk.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)
        self.assertIn("uso:", scritto.getvalue())

    def test_righe_dello_stato(self):
        righe = pk._righe_stato({"fermo": "", "oggi": {}, "gettoni": [{"nome": "github-copia", "scade": ADESSO}],
                                 "chiavi": [{"nome": "a", "messa": "2027-01-01", "scade": "2027-02-01"}, {"nome": "b", "messa": "2027-01-01", "scade": None}]})
        self.assertTrue(righe[0].startswith("ACCESO") and "scade il 2027-02-01" in righe[1] and "senza scadenza" in righe[2] and "gettone" in righe[3])


class InstallaTest(Base):
    """Installarlo."""

    def test_installa_scrive_i_fogli_e_non_tocca_le_regole_gia_fatte(self):
        cartella = self.cartella()
        comandi = []

        def esegui(comando, **_):
            comandi.append(comando[0])
            return types.SimpleNamespace(returncode=1)
        pk.installa(cartella, esegui=esegui, chi=_utente)
        self.assertEqual(comandi, ["id", "useradd", "systemctl", "systemctl", "systemctl"])
        regole = cartella / "etc/portachiavi/regole.json"
        import model_gateway
        gratuiti = json.loads(regole.read_text())["modelli"]
        scritti = json.loads((Path(model_gateway.__file__).parent / "tools/modelli_ammessi.json").read_text())["servizi"]
        per_i_clienti = {nome for servizio in scritti for nome in servizio["modelli"].values()}  # «servizio:modello» (O47)
        self.assertTrue(per_i_clienti and per_i_clienti < set(gratuiti))
        self.assertTrue(set(gratuiti) - per_i_clienti <= {*model_gateway.MODEL_CHAIN, *model_gateway.VISION_CHAIN})
        self.assertEqual((cartella / "opt/portachiavi/portachiavi.py").read_text(), Path(pk.__file__).read_text())
        regole.write_text("mie")
        pk.installa(cartella, esegui=esegui, chi=_utente)
        self.assertEqual(regole.read_text(), "mie")
        self.cambia(pk.os, "geteuid", lambda: 1002)
        scritto = self.ascolta()
        self.assertEqual(pk.main(["installa"]), 1)
        self.assertIn("serve sudo", scritto.getvalue())

    def test_installa_si_ferma_senza_la_casa_o_da_una_copia_della_casa(self):
        def nessuno(_nome):
            raise KeyError
        cartella, io_casa = self.cartella(), types.SimpleNamespace(pw_uid=Path(pk.__file__).stat().st_uid, pw_dir="/srv/x")
        for chi, motivo in ((nessuno, "non c'è"), (lambda _: types.SimpleNamespace(pw_uid=5, pw_dir="/srv/a b"), "nome strano"),
                            (lambda _: io_casa, "riscrivere la casa")):
            with self.subTest(motivo=motivo), self.no(motivo):
                pk.installa(cartella, esegui=mock.Mock(side_effect=AssertionError), chi=chi)
        self.assertEqual(list(cartella.iterdir()), [])

    def test_il_servizio_ha_i_suoi_ripari(self):
        testo = pk.FOGLI["/etc/systemd/system/portachiavi.service"]
        for riga in ("User=portachiavi", "LimitCORE=0", "MemorySwapMax=0", "NoNewPrivileges=yes", "CapabilityBoundingSet=", "ProtectHome=tmpfs"):
            self.assertTrue(re.search(rf"^{re.escape(riga)}$", testo, re.M), riga)

    def test_la_chiave_di_freellmapi_non_sta_nella_descrizione_del_contenitore(self):
        testo = pk.FOGLI["/etc/portachiavi/docker-compose.portachiavi.yml"]
        self.assertTrue("env_file: !reset []" in testo and "environment" not in testo)

    def test_servi_parte_chiuso_e_non_si_lascia_fotografare(self):
        scritto = self.ascolta()
        dati = self.dati()
        corta = self.cartella()
        fatte = []
        self.cambia(pk, "_chiudi_la_memoria", lambda: fatte.append("memoria"))
        regole = corta / "regole.json"
        regole.write_text('{"uid_casa": 1002}')
        pk.servi(dati, regole, corta / "p", None, 0, aspetta=lambda: fatte.append("aspetta"))
        self.assertTrue(fatte == ["memoria", "aspetta"] and "scrivere la parola" in scritto.getvalue())
        self.cambia(pk, "servi", lambda *_a, **_k: None)
        self.assertEqual(pk.main(["servi"]), 0)

    def test_niente_foto_della_memoria(self):
        chieste = []
        self.cambia(pk.sys, "platform", "linux")
        self.cambia(pk.ctypes, "CDLL", lambda _: types.SimpleNamespace(prctl=lambda *a: chieste.append(a)))
        pk._chiudi_la_memoria()
        self.assertEqual(chieste, [(4, 0, 0, 0, 0)])


if __name__ == "__main__":
    unittest.main()
