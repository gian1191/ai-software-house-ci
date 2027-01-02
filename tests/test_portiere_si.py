"""O41: il sì di Titolare per `main`. Telegram e GitHub sono finti; ogni motivo per cui non entra niente ha la sua prova."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tools import portiere_progetto, portiere_si as si, workspace

CHIAVE = Ed25519PrivateKey.generate()
PUBBLICA = CHIAVE.public_key().public_bytes_raw()
SEGRETO = base64.b32encode(b"12345678901234567890123456789012").decode()  # quello degli esempi SHA-256 della regola RFC 6238
IO, ALTRO = 1001, 2002
ORA = 1_800_000_000.0


def sha(nome: str) -> str:
    return hashlib.sha1(nome.encode(), usedforsecurity=False).hexdigest()


class Mondo:
    """Un GitHub con i suoi alberi, e un Telegram che ricorda i messaggi."""

    def __init__(self):
        self.oggetti: dict[str, dict] = {}
        self.rami: dict[str, str] = {}
        self.scritti: list[dict] = []
        self.chiamate: list[tuple[str, dict]] = []
        self.muto: set[str] = set()
        self.a_meta = None  # che cosa succede mentre GitHub risponde
        self.pagina = 100

    def albero(self, file: dict) -> str:
        voci = [{"name": nome, "mode": "40000" if isinstance(cosa, dict) else "33188", "type": "tree" if isinstance(cosa, dict) else "blob",
                 "oid": self.albero(cosa) if isinstance(cosa, dict) else sha("file" + cosa)} for nome, cosa in sorted(file.items())]
        numero = sha(json.dumps(voci))
        self.oggetti[numero] = {"entries": voci}
        return numero

    def salva(self, messaggio: str, file: dict, prima: str | None = None) -> str:
        albero = self.albero(file)
        numero = sha(f"{messaggio}{albero}{prima}")
        self.oggetti[numero] = {"oid": numero, "message": messaggio, "messageHeadline": messaggio.partition("\n")[0], "tree": {"oid": albero},
                                "parents": {"nodes": [{"oid": prima}] if prima else []}}
        return numero

    def _trova(self, nome: str) -> dict | None:
        nome = self.rami.get(nome.removeprefix("refs/heads/"), nome)
        trovati = [valore for numero, valore in self.oggetti.items() if numero.startswith(nome)]
        return trovati[0] if len(trovati) == 1 else None

    def _storia(self, da: str, dopo: str) -> dict:
        fila, numero = [], da
        while numero:
            fila.append(self.oggetti[numero])
            genitori = self.oggetti[numero]["parents"]["nodes"]
            numero = genitori[0]["oid"] if genitori else ""
        inizio = int(dopo or 0)
        return {"nodes": fila[inizio:inizio + self.pagina], "pageInfo": {"endCursor": str(inizio + self.pagina)}}

    async def chiedi(self, metodo, indirizzo, testate, dati):
        self.chiamate.append((indirizzo, testate))
        if any(parte in indirizzo for parte in self.muto):
            raise si.NonSo("un sito non risponde")
        if "telegram" in indirizzo:
            if indirizzo.endswith("sendMessage"):
                self.scritti.append(dati)
            return {"ok": True}
        if self.a_meta:
            fai, self.a_meta = self.a_meta, None
            fai()
        risposta = {}
        for nome, chiave in re.findall(r'(\w+):object\(\w+:"([^"]+)"\)', dati["query"]):
            trovato = self._trova(chiave)
            if trovato and "history" in dati["query"]:
                dopo = re.search(r'after:"(\d+)"', dati["query"])
                trovato = {"history": self._storia(chiave, dopo[1] if dopo else "")}
            risposta[nome] = trovato
        return {"data": {"repository": risposta}}


async def firma(chiave, testo):
    assert chiave == "chiave-della-firma"
    return CHIAVE.sign(testo)


CHIAVI = {"bot": "9:bot", "parola_telegram": "tele", "parola_portiere": "porti", "parola_mac": "mac", "padrone": str(IO), "codici": "radice", "github": "legge",
          "firma": "chiave-della-firma"}


def ricordo_con_app():
    """Quello che il programma ricorda quando l'app dei codici è già collegata."""
    sportello = si.Sportello(si.Chiavi(**CHIAVI), {}, lambda _: None, None, firma)
    sportello.stato["app"] = {"sale": "sale", "riserva": []}
    return sportello.stato, sportello._segreto(sportello.stato["app"])


class Scena(unittest.TestCase):
    def setUp(self):
        self.mondo = mondo = Mondo()
        self.adesso = ORA
        vecchi = {"README.md": "a", "ferma": {"z": "1"}, "tools": {"uno.py": "1", "hooks": {"g.py": "1"}}, "docs": {"x": "1"}}
        self.vecchia = mondo.salva("Unisce la PR 9: Per: una cosa già in main", vecchi)
        nuovi = {"README.md": "b", "ferma": {"z": "1"}, "tools": {"uno.py": "2", "hooks": {"g.py": "2"}}, "nuova": {"y": "1"}}
        uno = mondo.salva("Unisce la PR 10: Per: i colori dell'ufficio", {**vecchi, "README.md": "b"}, self.vecchia)
        rientro = mondo.salva("Unisce main in sviluppo (promozioni)", {**vecchi, "README.md": "b"}, uno)
        self.punta = mondo.salva("Unisce la PR 11: Per (riservato): una riparazione\n\nlungo", nuovi, rientro)
        self.main = mondo.salva(f"Promozione da sviluppo {self.vecchia[:9]}: una cosa", vecchi)
        mondo.rami |= {"main": self.main, "sviluppo": self.punta}
        self.salvati: list[str] = []
        stato, self.segreto = ricordo_con_app()
        self.sportello = self.nuovo(stato)
        self.numero = 0

    def nuovo(self, stato):
        return si.Sportello(si.Chiavi(**CHIAVI), stato, lambda dati: self.salvati.append(json.dumps(dati)), self.mondo.chiedi, firma,
                            lambda: self.adesso)

    def apri(self, punta=None):
        codice, dati = self.porta("/apri", {"punta": punta or self.punta}, Authorization="Bearer porti")
        self.assertEqual(codice, 200)
        return dati

    def porta(self, strada, dati, metodo="POST", **testate):
        corpo = dati if isinstance(dati, str) else json.dumps(dati)
        return asyncio.run(self.sportello.porta(metodo, strada, testate.get, corpo))

    def arriva(self, **cosa):
        self.numero += 1
        arrivo = {"update_id": self.numero, **cosa}
        prima = len(self.mondo.scritti)
        codice, _ = asyncio.run(self.sportello.porta("POST", "/telegram", {"X-Telegram-Bot-Api-Secret-Token": "tele"}.get, json.dumps(arrivo)))
        self.assertEqual(codice, 200)
        return "\n".join(uno["text"] for uno in self.mondo.scritti[prima:])

    def tocca(self, chi=IO, dati=None):
        return self.arriva(callback_query={"id": "7", "from": {"id": chi}, "data": dati or self.tasto()})

    def tasto(self):
        return next(uno for uno in reversed(self.mondo.scritti) if "inline_keyboard" in uno.get("reply_markup", {}))["reply_markup"]["inline_keyboard"][0][0]["callback_data"]

    def scrive(self, testo=None, chi=IO, chat="private"):
        return self.arriva(message={"from": {"id": chi}, "chat": {"id": chi, "type": chat}, "text": testo or self.codice()})

    def codice(self, spostato=0):
        return si.codice(self.segreto, int(self.adesso // 30) + spostato)

    def controlla(self, dati, **cambi):
        scelte = {"base": self.main, "punta": self.punta, "adesso": self.adesso} | cambi
        return si.controlla(dati["testo"], dati["firma"], PUBBLICA, **scelte)

    def niente(self):
        self.assertNotIn("firma", self.apri())


class IlSiGiusto(Scena):
    def test_tocco_e_codice_danno_un_si_firmato_per_quella_versione(self):
        prima = self.apri()
        self.assertEqual(prima["stato"], "aspetta")
        self.assertRegex(prima["numero"], r"^\d\d-\d\d$")
        testo = self.mondo.scritti[0]["text"]
        self.assertEqual(self.mondo.scritti[0]["chat_id"], IO)
        for parte in (prima["numero"], "Tocca le protezioni: sì, 1 file (tools/hooks/g.py).", "File che cambiano: 5.", "main (2)",
                      "• 11 · Per (riservato): una riparazione\n• 10 · Per: i colori dell'ufficio"):
            self.assertIn(parte, testo)
        self.assertNotIn("già in main", testo)
        self.assertIn("codice a 6 cifre", self.tocca())
        self.assertIn("Codice giusto", self.scrive(f"{self.codice()[:3]} {self.codice()[3:]}"))
        fatto = self.apri()
        self.assertEqual((fatto["stato"], fatto["numero"]), ("si", prima["numero"]))
        self.assertEqual(self.controlla(fatto)["gruppo"], ["11 · Per (riservato): una riparazione", "10 · Per: i colori dell'ufficio"])
        self.assertIn("c'è già", self.tocca())
        self.assertEqual(json.loads(self.salvati[-1]), self.sportello.stato)

    def test_si_riparte_dal_ricordo(self):
        self.apri()
        self.tocca()
        self.sportello = self.nuovo(json.loads(self.salvati[-1]))
        self.assertIn("Codice giusto", self.scrive())

    def test_la_chiave_di_github_e_quella_del_bot_vanno_solo_al_loro_posto(self):
        self.apri()
        for indirizzo, testate in self.mondo.chiamate:
            self.assertEqual("legge" in str(testate), "api.github.com" in indirizzo)
            self.assertEqual("9:bot" in indirizzo, "api.telegram.org" in indirizzo)
        self.assertNotIn("legge", repr(self.sportello.chiavi))


class NonEntra(Scena):
    def test_codice_senza_tocco(self):
        self.apri()
        self.assertIn("prima tocca", self.scrive())
        self.niente()

    def test_tocco_senza_codice(self):
        self.apri()
        self.tocca()
        self.assertIn("solo le 6 cifre", self.scrive("sì"))
        self.niente()

    def test_codice_sbagliato_e_blocco_dopo_cinque(self):
        self.apri()
        self.tocca()
        falso = f"{(int(self.codice()) + 1) % 1_000_000:06d}"
        for restano in (4, 3, 2, 1):
            self.assertIn(f"ancora {restano} volte", self.scrive(falso))
        self.assertIn("Troppi", self.scrive(falso))
        self.assertIn("Troppi", self.scrive())
        self.assertIn("Troppi", self.tocca())
        self.assertEqual(self.apri()["stato"], "fermo")
        self.adesso += si.GIORNO
        self.assertEqual(self.apri()["stato"], "aspetta")
        self.tocca()
        self.assertIn("Codice giusto", self.scrive())

    def test_gli_errori_si_contano_anche_fra_richieste_diverse(self):
        self.sportello.stato["errori"] = 4
        self.apri()
        self.tocca()
        self.assertIn("Troppi", self.scrive("000000" if self.codice() != "000000" else "000001"))

    def test_codice_usato_due_volte(self):
        self.apri()
        self.tocca()
        buono, dopo = self.codice(), self.codice(1)
        self.scrive(buono)
        self.sportello.stato["richiesta"] = None
        self.apri()
        self.tocca()
        self.assertIn("già usato", self.scrive(buono))
        self.assertIn("già usato", self.scrive(self.codice(-1)))  # nemmeno uno più vecchio
        self.niente()
        self.assertIn("Codice giusto", self.scrive(dopo))

    def test_un_altro_account(self):
        self.apri()
        self.assertIn("altro account", self.tocca(chi=ALTRO))
        self.assertEqual(self.scrive(chi=ALTRO), "")  # un avviso al giorno
        self.assertIn("prima tocca", self.scrive())
        self.tocca()
        self.assertEqual(self.scrive(chi=ALTRO), "")
        self.niente()
        self.assertEqual({uno["chat_id"] for uno in self.mondo.scritti}, {IO})

    def test_dentro_un_gruppo_non_vale(self):
        self.apri()
        self.tocca()
        self.assertEqual(self.scrive(chat="group"), "")
        self.niente()

    def test_si_aspettano_solo_cinque_minuti(self):
        self.apri()
        self.tocca()
        self.adesso += si.PER_IL_CODICE
        self.assertIn("più di 5 minuti", self.scrive())
        self.niente()

    def test_messaggio_vecchio(self):
        self.assertIn("vecchio", self.tocca(dati="si:x"))
        self.apri()
        self.assertIn("vecchio", self.tocca(dati="si:x"))
        self.assertIn("prima tocca", self.scrive())

    def test_lo_stesso_arrivo_due_volte_conta_una_volta(self):
        self.apri()
        self.tocca()
        self.scrive("000000" if self.codice() != "000000" else "000001")
        self.numero -= 1
        self.assertEqual(self.scrive("000000"), "")
        self.assertEqual(self.sportello.stato["errori"], 1)

    def test_arrivi_che_non_servono(self):
        self.assertEqual(self.arriva(), "")
        self.assertEqual(self.arriva(message={"from": None}), self.mondo.scritti[-1]["text"])


class VersioneCambiata(Scena):
    def cambia(self):
        nuova = self.mondo.salva("Lavoro senza richiesta", {"altro": "1"}, self.punta)
        self.mondo.rami["sviluppo"] = nuova
        return nuova

    def test_una_versione_nuova_vuole_un_si_nuovo(self):
        self.apri()
        vecchio = self.tasto()
        nuova = self.cambia()
        self.assertEqual(self.apri(nuova)["stato"], "aspetta")
        self.assertIn("senza richiesta · Lavoro", self.mondo.scritti[-1]["text"])
        self.assertIn("vecchio", self.tocca(dati=vecchio))
        self.tocca()
        self.scrive()
        fatto = self.apri(nuova)
        self.assertEqual(self.controlla(fatto, punta=nuova)["punta"], nuova)
        with self.assertRaisesRegex(si.NonVale, "altra versione"):
            self.controlla(fatto)

    def test_il_portiere_non_cambia_la_domanda_mentre_lui_risponde(self):
        numero = self.apri()["numero"]
        self.tocca()
        nuova = self.cambia()
        self.assertEqual(self.apri(nuova), {"stato": "occupato", "numero": numero})
        self.scrive()
        self.assertEqual(self.apri(nuova)["stato"], "occupato")
        self.assertEqual(self.apri()["stato"], "si")

    def test_main_cambiato_prima_del_tocco(self):
        self.apri()
        self.mondo.rami["main"] = self.vecchia
        self.assertIn("main è cambiato", self.tocca())
        self.assertIsNone(self.sportello.stato["richiesta"])

    def test_main_cambiato_prima_del_codice(self):
        self.apri()
        self.tocca()
        self.mondo.rami["main"] = self.vecchia
        self.assertIn("main è cambiato", self.scrive())
        self.assertIsNone(self.sportello.stato["richiesta"])

    def test_main_cambiato_dopo_il_si(self):
        self.apri()
        self.tocca()
        self.scrive()
        self.mondo.rami["main"] = self.mondo.salva(f"Promozione da sviluppo {self.punta[:9]}: x", {"z": "1"})
        self.assertEqual(self.apri()["stato"], "non so")
        self.assertIsNone(self.sportello.stato["richiesta"])

    def test_richiesta_nuova_mentre_si_controlla(self):
        self.apri()
        vecchio = self.tasto()
        self.mondo.a_meta = lambda: self.sportello.stato.update(richiesta=None)
        self.assertIn("richiesta nuova", self.tocca(dati=vecchio))
        self.apri()
        self.tocca()
        self.mondo.a_meta = lambda: self.sportello.stato.update(richiesta=None)
        self.assertIn("richiesta nuova", self.scrive())

    def test_richiesta_nuova_mentre_si_firma(self):
        self.apri()
        self.tocca()

        async def lenta(chiave, testo):
            self.sportello.stato["richiesta"] = None
            return b"x"
        self.sportello.firma = lenta
        self.assertIn("richiesta nuova", self.scrive())
        self.assertIsNone(self.sportello.stato["richiesta"])

    def test_due_domande_insieme(self):
        def altra():
            self.sportello.stato["richiesta"] = {"id": "altra"}
        self.mondo.a_meta = lambda: setattr(self.mondo, "a_meta", altra)
        self.assertIn("riprova", self.apri()["perche"])

    def test_si_scaduto_senza_essere_usato(self):
        self.apri()
        self.tocca()
        self.scrive()
        vecchio = self.apri()
        self.adesso += si.VALE
        self.assertEqual(self.apri()["stato"], "aspetta")
        with self.assertRaisesRegex(si.NonVale, "scaduto"):
            self.controlla(vecchio)


class SenzaRisposta(Scena):
    def test_nessun_tocco_per_giorni(self):
        """Un promemoria al giorno, mai un sì da solo. I lavori nuovi vanno in un'altra richiesta."""
        for ora in range(0, 72, 6):
            self.adesso = ORA + ora * 3600
            self.assertEqual(self.apri()["stato"], "aspetta")
        self.assertEqual(len(self.mondo.scritti), 3)
        self.assertIn("Promemoria", self.mondo.scritti[-1]["text"])
        nuova = self.mondo.salva("Unisce la PR 12: Per: un'altra", {"altro": "1"}, self.punta)
        self.mondo.rami["sviluppo"] = nuova
        self.assertEqual(self.apri(nuova)["stato"], "aspetta")
        self.assertIn("main (3)", self.mondo.scritti[-1]["text"])

    def test_telegram_muto(self):
        self.mondo.muto.add("telegram")
        self.assertEqual(self.apri(), {"stato": "non so", "perche": "Telegram non risponde"})
        self.mondo.muto.clear()
        self.assertEqual(self.apri()["stato"], "aspetta")
        self.assertIn("gruppo di lavori pronto", self.mondo.scritti[0]["text"])

    def test_github_muto(self):
        self.apri()
        self.mondo.muto.add("github")
        self.assertIn("GitHub non risponde", self.tocca())
        self.assertEqual(self.apri()["stato"], "non so")
        self.mondo.muto.clear()
        self.assertIn("prima tocca", self.scrive())

    def test_github_muto_dopo_il_codice_vuole_un_altro_tocco(self):
        self.apri()
        self.tocca()
        self.mondo.muto.add("github")
        self.assertIn("GitHub non risponde", self.scrive())
        self.mondo.muto.clear()
        self.assertIn("prima tocca", self.scrive(self.codice(1)))


class CheCosaEntra(Scena):
    def perche(self, punta=None):
        dati = self.apri(punta)
        self.assertEqual((dati["stato"], self.mondo.scritti), ("non so", []))
        return dati["perche"]

    def test_versione_scritta_male(self):
        for punta in ("main", 7, self.punta.upper()):
            self.assertEqual(self.perche(punta), "manca la versione")

    def test_versione_fuori_da_sviluppo_o_gia_dentro(self):
        self.assertIn("non è in sviluppo", self.perche("a" * 40))
        self.assertIn("niente di nuovo", self.perche(self.vecchia))

    def test_main_che_non_e_una_promozione(self):
        self.mondo.rami["main"] = self.vecchia
        self.assertIn("non è una promozione", self.perche())

    def test_un_ramo_col_nome_della_promozione_non_nasconde_un_lavoro(self):
        """Git preferisce un ramo che si chiama come i primi segni di un salvataggio al salvataggio vero."""
        cattiva = self.mondo.salva("Unisce la PR 12: Per: cambia un guardiano", {"tools": {"hooks": {"g.py": "x"}}}, self.punta)
        buona = self.mondo.salva("Unisce la PR 13: Per: un colore", {"tools": {"hooks": {"g.py": "x"}}, "x.md": "1"}, cattiva)
        self.mondo.rami |= {"sviluppo": buona, self.vecchia[:9]: cattiva}
        self.assertIn("un ramo ha il nome", self.perche(buona))

    def test_un_lavoro_senza_richiesta_sta_in_cima(self):
        punta = self.mondo.salva("cambio diretto", {"a": "0"}, self.punta)
        for numero in range(si.RIGHE + 1):
            punta = self.mondo.salva(f"Unisce la PR {20 + numero}: Per: cosa {numero}", {"a": str(numero + 1)}, punta)
        self.mondo.rami["sviluppo"] = punta
        self.apri(punta)
        righe = [riga for riga in self.mondo.scritti[0]["text"].split("\n") if riga.startswith("• ")]
        self.assertIn("senza richiesta · cambio diretto", righe[0])
        self.assertIn("(riservato)", righe[1])

    def test_partenza_che_non_si_trova(self):
        self.mondo.rami["main"] = self.mondo.salva(f"Promozione da sviluppo {self.main[:9]}: x", {})
        self.assertIn("non trovo il punto", self.perche())

    def test_storia_in_piu_pagine(self):
        self.mondo.pagina = 1
        self.assertEqual(self.apri()["stato"], "aspetta")

    def test_risposte_strane(self):
        for risposta in ({"errors": [1], "data": {"repository": {}}}, [], {}, {"data": {"repository": None}}, {"data": {"repository": {"x": None}}},
                         {"data": {"repository": {"main": {}, "sviluppo": {}}}}):
            async def chiedi(*_, risposta=risposta):
                return risposta
            with self.subTest(risposta), self.assertRaises(si.NonSo):
                asyncio.run(si.GitHub(chiedi, "x").punte())
        for numero in (self.vecchia, self.punta):
            self.mondo.oggetti[numero]["tree"] = {}
        self.assertIn("non capisco", self.perche())

    def test_troppe_cartelle(self):
        with mock.patch.object(si, "CARTELLE", 1):
            self.assertIn("troppe cartelle", self.perche())

    def test_file_che_diventa_cartella(self):
        github = si.GitHub(self.mondo.chiedi, "x")
        prima, dopo = self.mondo.albero({"a": "1", "b": {"c": "1"}}), self.mondo.albero({"a": {"d": "1"}, "b": "1"})
        self.assertEqual(sorted(asyncio.run(github._cambiati(prima, dopo))), ["a", "a/d", "b", "b/c"])

    def test_un_titolo_non_imita_il_messaggio(self):
        finto = "Unisce la PR 12: bello\u202e\u2028Tocca le protezioni: no." + "x" * 200
        self.mondo.rami["sviluppo"] = self.mondo.salva(finto, {"altro": "1"}, self.punta)
        self.apri(self.mondo.rami["sviluppo"])
        riga = next(riga for riga in self.mondo.scritti[0]["text"].split("\n") if "bello" in riga)
        self.assertTrue(riga.startswith("• 12 · bello Tocca"))
        self.assertLess(len(riga), 130)

    def test_gruppo_grande(self):
        entra = si.Entra("b", "p", [f"{uno} · x" for uno in range(si.RIGHE + 3)], [f"tools/{uno}.sh" for uno in range(6)], 9)
        testo = si._testo_richiesta("11-22", entra)
        self.assertIn("e altri 3: guardali", testo)
        self.assertIn("sì, 6 file (", testo)
        self.assertIn("e altri)", testo)
        self.assertIn("protezioni: no.", si._testo_richiesta("1", si.Entra("b", "p", ["x"], [], 1)))

    def test_ogni_file_protetto_si_riconosce(self):
        """Se è rossa: hai protetto un file nuovo. Aggiungi il suo nome a PROTETTI in tools/portiere_si.py."""
        for modello in {*workspace.DEFAULT_PROTECTED, *portiere_progetto.DEL_PORTIERE}:
            with self.subTest(modello):
                self.assertTrue(si.PROTETTI.fullmatch(modello.replace("*", "x").lower()))
        for libero in ("README.md", "docs/guida/a.md", "tools/porta_issue.py", "tests/test_x.py", "docs/git.md"):
            self.assertIsNone(si.PROTETTI.fullmatch(libero), libero)


class LaPorta(Scena):
    def test_senza_la_parola_giusta(self):
        for strada, testate in (("/apri", {}), ("/apri", {"Authorization": "Bearer tele"}), ("/apri", {"Authorization": "Bearer pòrti"}),
                                ("/telegram", {}), ("/telegram", {"Authorization": "Bearer porti"}), ("/altro", {"Authorization": "Bearer porti"})):
            with self.subTest(strada=strada, testate=testate):
                self.assertEqual(self.porta(strada, {"punta": self.punta}, **testate), (404, {}))
        self.assertEqual(self.porta("/apri", {}, metodo="GET", Authorization="Bearer porti"), (404, {}))
        self.assertEqual(self.mondo.chiamate, [])

    def test_domande_rovinate(self):
        for corpo in ("{", "[]", "[" * 50_000, " " * si.GRANDE + "{}"):
            self.assertEqual(self.porta("/apri", corpo, Authorization="Bearer porti"), (400, {}))

    def test_senza_una_chiave_non_si_parte(self):
        for nome in CHIAVI:
            with self.subTest(nome), self.assertRaises(si.NonSo):
                si.Chiavi(**CHIAVI | {nome: ""})
        with self.assertRaises(si.NonSo):
            si.Chiavi(**CHIAVI | {"padrone": "tutti"})


class ICodici(unittest.TestCase):
    def test_gli_esempi_della_regola(self):
        for quando, atteso in ((59, "119246"), (1111111109, "084774"), (1234567890, "819424"), (20000000000, "737706")):
            self.assertEqual(si.codice(SEGRETO, quando // 30), atteso)

    def test_un_codice_prima_o_dopo_e_non_di_piu(self):
        ora = int(ORA // 30)
        for spostato, buono in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
            self.assertEqual(si.passo_giusto(SEGRETO, si.codice(SEGRETO, ora + spostato), ORA, 0), ora + spostato if buono else None)


class LAppDeiCodici(Scena):
    """La prima accensione: il QR una volta sola, e l'app vale dopo il primo codice giusto."""

    def setUp(self):
        super().setUp()
        self.sportello = self.nuovo({})

    def app(self, cosa=None):
        codice, dati = self.porta("/app", {"cosa": cosa}, Authorization="Bearer mac")
        self.assertEqual(codice, 200)
        return dati

    def accende(self):
        dati = self.app("qr")
        self.segreto = dati["segreto"]
        return dati

    def test_il_primo_codice_giusto_accende_e_poi_il_si_funziona(self):
        self.assertEqual(self.app(), {"stato": "spenta"})
        self.assertIn("non è ancora collegata", self.scrive("123456"))
        self.assertEqual(self.apri(), {"stato": "non so", "perche": "l'app dei codici non è ancora collegata"})
        self.accende()
        self.assertEqual(self.app(), {"stato": "aspetta"})
        self.assertEqual(self.apri()["stato"], "non so")
        self.assertIn("è collegata", self.scrive())
        self.assertEqual(self.app("qr")["stato"], "accesa")
        self.apri()
        self.tocca()
        self.assertIn("già usato", self.scrive())  # il codice dell'accensione non dà anche un sì
        self.adesso += 30
        self.scrive()
        self.controlla(self.apri())

    def test_il_qr_si_da_una_volta_sola_e_scade(self):
        primo = self.accende()
        self.assertEqual(self.app("qr"), {"stato": "aspetta"})
        vecchio = self.codice()
        self.adesso += si.PER_IL_QR
        self.assertIn("non è ancora collegata", self.scrive(vecchio))
        self.assertNotEqual(self.accende()["segreto"], primo["segreto"])
        self.adesso += 1
        self.scrive(si.codice(primo["segreto"], int(self.adesso // 30)))
        self.assertEqual(self.app(), {"stato": "aspetta"})

    def test_troppi_codici_sbagliati_buttano_il_qr(self):
        self.accende()
        self.assertIn("solo le 6 cifre", self.scrive("ciao"))
        sbagliato = f"{(int(self.codice()) + 1) % 10 ** 6:06d}"
        giusti = {self.codice(spostato) for spostato in (-1, 0, 1)}
        self.assertNotIn(sbagliato, giusti)
        for restano in range(si.ERRORI - 1, 0, -1):
            self.assertIn(f"ancora {restano} volte", self.scrive(sbagliato))
        self.assertIn("non vale più", self.scrive(sbagliato))
        self.assertIn("non è ancora collegata", self.scrive())
        self.assertEqual(self.app(), {"stato": "spenta"})

    def test_un_altro_account_non_accende(self):
        self.accende()
        self.scrive(chi=ALTRO)
        self.assertEqual(self.app(), {"stato": "aspetta"})

    def test_nella_memoria_non_ci_sono_segreti(self):
        dati = self.accende()
        self.scrive()
        self.assertEqual(len(base64.b32decode(dati["segreto"] + "====")), 32)
        self.assertEqual(len(set(dati["riserva"])), 10)
        for codice in dati["riserva"]:
            self.assertRegex(codice, r"\AR(-[A-Z2-7]{4}){4}\Z")
        for segreto in (dati["segreto"], *dati["riserva"]):
            self.assertNotIn(segreto, "".join(self.salvati))
        self.assertEqual(len(self.sportello.stato["app"]["riserva"]), 10)

    def test_si_ricorda_dopo_un_riavvio_ma_non_con_una_radice_nuova(self):
        self.accende()
        self.scrive()
        ricordo = json.loads(self.salvati[-1])
        self.sportello = self.nuovo(ricordo)
        self.assertEqual(self.app()["stato"], "accesa")
        with mock.patch.dict(CHIAVI, codici="altra"):
            self.sportello = self.nuovo(ricordo)
        self.assertEqual(self.app(), {"stato": "spenta"})
        self.assertEqual(set(self.sportello.stato), {"radice"})

    def test_solo_con_la_parola_del_computer(self):
        for parola in ("porti", "tele", ""):
            self.assertEqual(self.porta("/app", {"cosa": "qr"}, Authorization=f"Bearer {parola}"), (404, {}))
        self.assertEqual(self.porta("/apri", {"punta": self.punta}, Authorization="Bearer mac"), (404, {}))


class CambioApp(Scena):
    """L'app vecchia vale finché quella nuova non ha dato il suo primo codice giusto."""

    def setUp(self):
        super().setUp()
        self.sportello = self.nuovo({})
        dati = self.app("qr")
        self.segreto, self.riserva = dati["segreto"], dati["riserva"]
        self.scrive()
        self.adesso += 60

    def app(self, cosa=None):
        return self.porta("/app", {"cosa": cosa}, Authorization="Bearer mac")[1]

    def sbagliato(self):
        return next(f"{numero:06d}" for numero in range(9) if f"{numero:06d}" not in {self.codice(posto) for posto in (-1, 0, 1)})

    def permesso(self, codice=None):
        self.assertIn("app di adesso", self.scrive(si.CAMBIA))
        return self.scrive(codice)

    def test_dal_tasto_all_app_nuova(self):
        vecchio, tasto = self.segreto, self.mondo.scritti[-1]["reply_markup"]["keyboard"][0][0]["text"]
        prima = self.app()
        self.scrive(tasto)
        risposta = self.scrive()
        pezzo = self.mondo.scritti[-1]["entities"][0]
        self.assertEqual(risposta.encode("utf-16-le")[pezzo["offset"] * 2:][:pezzo["length"] * 2].decode("utf-16-le"), si.RIGA)
        self.assertNotIn("Ti restano", risposta)
        nuova = self.app("qr")
        self.assertEqual(nuova["stato"], "qr")
        self.assertNotEqual(nuova["quale"], prima["quale"])
        self.assertEqual(self.app("qr"), {"stato": "aspetta"})
        self.adesso += 60
        self.assertIn("dell'app nuova", self.scrive())  # un codice della vecchia non collega la nuova
        self.assertEqual(self.app(), {"stato": "aspetta"})
        self.segreto = nuova["segreto"]
        self.assertIn("adesso vale l'app nuova", self.scrive())
        self.assertEqual(self.app(), {"stato": "accesa", "quale": nuova["quale"]})
        self.adesso += 60
        self.apri()
        self.tocca()
        self.assertIn("sbagliato", self.scrive(si.codice(vecchio, int(self.adesso // 30))))
        self.assertIn("Codice giusto", self.scrive())
        self.controlla(self.apri())
        self.assertIn("sbagliato", self.permesso(self.riserva[0]))  # i codici di riserva di prima non valgono più

    def test_senza_codice_niente_qr(self):
        self.assertEqual(self.app("qr")["stato"], "accesa")
        self.scrive(si.CAMBIA)
        self.assertEqual(self.app("qr")["stato"], "accesa")
        self.assertIn("sbagliato", self.scrive(self.sbagliato()))
        self.assertIn("Mi serve il codice", self.scrive("R-ABC"))
        self.assertEqual(self.app("qr")["stato"], "accesa")
        self.assertEqual(self.scrive(si.CAMBIA, chi=ALTRO).count("altro account"), 1)

    def test_lo_stesso_codice_non_vale_per_il_cambio_e_per_un_si(self):
        self.permesso()
        self.apri()
        self.tocca()
        self.assertIn("già usato", self.scrive())
        self.niente()

    def test_i_minuti_contano(self):
        self.scrive(si.CAMBIA)
        self.adesso += si.PER_IL_CODICE
        self.assertIn("non aspetto nessun codice", self.scrive())
        self.assertIn("Codice giusto", self.permesso())
        self.adesso += si.PER_IL_QR
        self.assertEqual(self.app("qr")["stato"], "accesa")

    def test_se_ci_si_ferma_vale_ancora_la_vecchia(self):
        self.permesso()
        self.app("qr")
        self.apri()
        self.assertIn("Stai collegando l'app nuova", self.tocca())
        self.assertIn("app nuova", self.scrive("ciao"))
        for _ in range(si.ERRORI):
            self.adesso += 30
            risposta = self.scrive()
        self.assertIn("Vale ancora l'app vecchia", risposta)
        self.assertEqual(self.app("qr")["stato"], "accesa")
        self.adesso += 30
        self.tocca()
        self.assertIn("Codice giusto", self.scrive())

    def test_codice_di_riserva_una_volta_sola(self):
        self.assertIn("Codice giusto", self.permesso(self.riserva[0].lower()))
        self.assertIn("sbagliato", self.permesso(self.riserva[0]))
        for codice in self.riserva[1:6]:
            self.assertNotIn("Ti restano", self.permesso(codice))
        self.assertIn("Ti restano 3", self.permesso(self.riserva[6]))

    def test_un_codice_di_riserva_non_da_un_si(self):
        self.apri()
        self.tocca()
        self.assertIn("solo le 6 cifre", self.scrive(self.riserva[0]))
        self.niente()

    def test_gli_errori_si_contano_insieme_a_quelli_del_si(self):
        self.apri()
        self.tocca()
        for _ in range(3):
            self.scrive(self.sbagliato())
        self.scrive(si.CAMBIA)
        self.assertIn("ancora 1 volte", self.scrive("R-AAAA-AAAA-AAAA-AAAA"))
        self.assertIn("Troppi", self.scrive(self.sbagliato()))
        self.assertIn("Troppi", self.scrive(si.CAMBIA))
        self.assertIn("Troppi", self.scrive())
        self.assertEqual(self.app("qr")["stato"], "accesa")

    def test_il_codice_serve_all_ultima_cosa_toccata(self):
        self.apri()
        self.tocca()
        self.assertIn("Terminale", self.permesso())
        self.assertIn("prima tocca", self.scrive(self.codice(1)))  # il tocco di prima non vale più
        self.niente()
        self.adesso += 60
        self.scrive(si.CAMBIA)
        self.tocca()
        self.assertIn("Il tuo sì", self.scrive())

    def test_un_si_dato_con_l_app_vecchia_non_vale_piu(self):
        self.apri()
        self.tocca()
        self.scrive()
        self.assertEqual(self.apri()["stato"], "si")
        self.adesso += 60
        self.permesso()
        self.segreto = self.app("qr")["segreto"]
        self.scrive()
        self.niente()

    def test_la_riga_e_quella_della_guida(self):
        guida = Path(__file__).resolve().parent.parent / "docs/guida/mac-o-oracle.md"
        self.assertIn(f"`{si.RIGA}`", guida.read_text(encoding="utf-8"))


class IlControllo(Scena):
    def setUp(self):
        super().setUp()
        self.apri()
        self.tocca()
        self.scrive()
        self.si = self.apri()

    def test_firma_falsa(self):
        altra = base64.b64encode(Ed25519PrivateKey.generate().sign(si.SEGNO + self.si["testo"].encode())).decode()
        senza_segno = base64.b64encode(CHIAVE.sign(self.si["testo"].encode())).decode()
        for dati in ({"firma": altra}, {"firma": senza_segno}, {"firma": "?"}, {"firma": "è"}, {"testo": self.si["testo"].replace("11", "12")}):
            with self.subTest(dati), self.assertRaisesRegex(si.NonVale, "firma"):
                self.controlla(self.si | dati)

    def test_un_si_vale_per_un_main_solo(self):
        with self.assertRaisesRegex(si.NonVale, "altra versione"):
            self.controlla(self.si, base=self.punta)

    def test_un_altro_progetto(self):
        with mock.patch.object(si, "PROGETTO", "altro/progetto"), self.assertRaisesRegex(si.NonVale, "altra versione"):
            self.controlla(self.si)

    def test_ora_che_non_torna(self):
        self.controlla(self.si, adesso=ORA - si.OROLOGIO)
        for adesso in (ORA - si.OROLOGIO - 1, ORA + si.VALE):
            with self.assertRaisesRegex(si.NonVale, "scaduto"):
                self.controlla(self.si, adesso=adesso)


class SuCloudflare(unittest.TestCase):
    """Il pezzo che tocca Cloudflare, con i suoi attrezzi finti."""

    def setUp(self):
        self.risposta = '{"ok": true}'
        self.chieste: list[tuple] = []

        async def fetch(indirizzo, **scelte):
            self.chieste.append((indirizzo, scelte))

            async def testo():
                return self.risposta
            return SimpleNamespace(text=testo)

        async def importa(forma, chiave, *_):
            return serialization.load_der_private_key(chiave, None)

        async def sign(_, chiave, testo):
            return SimpleNamespace(to_bytes=lambda: chiave.sign(testo))

        class Base:
            def __init__(self, ctx, env):
                self.ctx, self.env = ctx, env

        finti = {"js": {"crypto": SimpleNamespace(subtle=SimpleNamespace(importKey=importa, sign=sign))}, "pyodide": {}, "pyodide.ffi": {"to_js": lambda x: x},
                 "workers": {"DurableObject": Base, "WorkerEntrypoint": Base, "fetch": fetch,
                             "Response": SimpleNamespace(json=lambda dati, status: (status, dati))}}
        moduli = {}
        for nome, voci in finti.items():
            moduli[nome] = ModuleType(nome)
            vars(moduli[nome]).update(voci)
        with mock.patch.dict(sys.modules, moduli), mock.patch.object(sys, "platform", "emscripten"):
            self.worker = runpy.run_path(si.__file__, run_name="portiere_si_worker")
        self.memoria: dict[str, str] = {}
        self.env = SimpleNamespace(**{nome.upper(): valore for nome, valore in CHIAVI.items()})
        ricordo = self.ricordo()
        self.env.RICORDO = SimpleNamespace(getByName=lambda _: ricordo)

    def ricordo(self):
        kv = SimpleNamespace(get=self.memoria.get, put=self.memoria.__setitem__)
        return self.worker["Ricordo"](SimpleNamespace(storage=SimpleNamespace(kv=kv)), self.env)

    def manda(self, strada, dati, **testate):
        async def testo():
            return json.dumps(dati)
        domanda = SimpleNamespace(method="POST", url=f"https://x.workers.dev{strada}?a=1", headers=testate, text=testo)
        return asyncio.run(self.worker["Default"](None, self.env).fetch(domanda))

    def test_una_domanda_arriva_e_si_ricorda(self):
        arrivo = {"update_id": 5, "message": {"from": {"id": IO}, "chat": {"type": "private"}, "text": "ciao"}}
        self.assertEqual(self.manda("/telegram", arrivo, **{"X-Telegram-Bot-Api-Secret-Token": "tele"}), (200, {}))
        self.assertEqual(json.loads(self.memoria["stato"])["visti"], [5])
        self.assertEqual(self.ricordo().sportello.stato["visti"], [5])
        self.assertTrue(self.chieste[0][0].endswith("/sendMessage"))
        self.assertEqual(self.manda("/telegram", arrivo), (404, {}))

    def test_un_guasto_non_racconta_la_chiave(self):
        self.memoria["stato"] = json.dumps(ricordo_con_app()[0])
        self.env.RICORDO = SimpleNamespace(getByName=lambda _: ricordo)
        ricordo = self.ricordo()
        self.risposta = "non è json"
        codice, dati = self.manda("/apri", {"punta": "a" * 40}, Authorization="Bearer porti")
        self.assertEqual((codice, dati), (200, {"stato": "non so", "perche": "un sito non risponde"}))

    def test_la_firma_e_quella_che_la_casa_controlla(self):
        grezza = CHIAVE.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        firmato = asyncio.run(self.worker["_firma"](base64.b64encode(grezza).decode(), b"ciao"))
        CHIAVE.public_key().verify(firmato, b"ciao")


if __name__ == "__main__":
    unittest.main()
