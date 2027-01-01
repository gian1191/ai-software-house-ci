"""Il portachiavi della macchina Oracle: tiene le chiavi criptate e fa le domande al posto della casa (ordine O39).

Comandi di Titolare, da amministratore (sudo), sulla copia installata in /opt/portachiavi:
    portachiavi.py crea                 la prima volta: sceglie la parola che apre le chiavi
    portachiavi.py metti <nome>         mette o cambia una chiave (non si vede mentre la scrivi); --scade AAAA-MM-GG
    portachiavi.py togli <nome>         toglie una chiave
    portachiavi.py apri                 dopo un riavvio: chiede la parola e apre
    portachiavi.py riaccendi            toglie lo spegnimento; poi serve «apri»
Comandi per tutti e due (la casa e Titolare):
    portachiavi.py stato                quali chiavi ci sono (solo i nomi) e quando scadono
    portachiavi.py spegni               le spegne tutte, subito
Per la macchina: `servi` (il programma sempre acceso), `installa` (una volta, con sudo) e `fogli` (fa vedere che cosa scrive).

Come sta al sicuro:
- gira con un utente suo: la casa non legge i suoi file né la sua memoria. Usa solo pezzi già presenti in Ubuntu;
- sul disco ogni chiave è criptata. La parola che le apre non sta sul disco: la scrive Titolare;
- una chiave si apre solo per il tempo di una domanda, poi si lascia. In memoria resta solo ciò che serve ad aprirle;
- la casa chiede un biglietto e con quello fa UNA domanda: una cosa sola, un modello solo, pochi minuti;
- le domande permesse sono un elenco fisso scritto qui, con un tetto al giorno;
- quando non è sicuro di qualcosa dice di no.

Che cosa NON protegge: chi comanda tutta la macchina (root) mentre le chiavi sono aperte può prenderle.
"""
from __future__ import annotations

import ast
import base64
import contextlib
import ctypes
import getpass
import hashlib
import http.client
import http.server
import json
import os
import pwd
import re
import secrets
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# `cryptography` si carica solo dove si apre la cassaforte: la casa usa questo file per chiedere i biglietti, e non le serve
DATI = Path("/var/lib/portachiavi")
REGOLE = Path("/etc/portachiavi/regole.json")
PORTA_CASA = Path("/run/portachiavi/porta.sock")
TUBO = Path("/run/portachiavi-freellmapi/chiave")
# Se c'è una di queste cartelle il portachiavi è installato, anche quando è fermo. Le scrive e le toglie solo root
INSTALLATO = (REGOLE.parent, Path("/opt/portachiavi"))
ASCOLTI = (Path("/proc/net/tcp"), Path("/proc/net/tcp6"))  # l'elenco di Linux: chi aspetta su quale porta
PORTA_HTTP = 3101
UTENTE_CASA = "casa"

CASSAFORTE, CONTI, SPENTO = "cassaforte.json", "conti.json", "spento.txt"
PAROLA_MINIMA = 20         # caratteri: chi ha il disco può provarne quante ne vuole
FORZA = 2 ** 17            # quanto costa ogni prova della parola (scrypt): 128 MB di memoria
VITA_BIGLIETTO = 300       # secondi
BIGLIETTI_VIVI = 100       # insieme
GETTONI_VIVI = 5           # insieme: così spegnerli tutti dura meno di un minuto
ORLO = 120                 # secondi: un gettone che scade fra così poco vale già come scaduto
CORPO_MASSIMO = 32 * 1024 * 1024
ATTESA_MODELLI, ATTESA_CORTA = 600, 8  # secondi
RIFIUTI_STRANI, FINESTRA = 20, 600     # tanti rifiuti in così pochi secondi = avviso
OGNI = 1.0                 # secondi fra un giro di guardia e l'altro
RESTITUITE = ("Content-Type", "Retry-After", "X-Routed-Via")  # della risposta passa solo questo, più il corpo
GITHUB = "https://api.github.com/installation/token"  # DELETE con il gettone stesso: GitHub lo spegne


@dataclass(frozen=True)
class Servizio:
    base: str
    azioni: dict[str, tuple[str, str]]  # nome → (metodo, percorso): tutto il resto è rifiutato
    tetto: int                          # domande al giorno
    con_modello: tuple[str, ...] = ()   # le azioni che nominano un modello, e deve essere uno di quelli ammessi
    padrone: int | None = None          # se sta su questa macchina: l'utente che deve tenere aperta la sua porta


# L'elenco fisso. Il nome del servizio è anche il nome della sua chiave.
SERVIZI = {
    "modelli": Servizio("http://127.0.0.1:3001/v1",
                        {"domanda": ("POST", "/chat/completions"), "immagine": ("POST", "/images/generations"),
                         "elenco": ("GET", "/models"), "fornitori": ("GET", "/providers")}, 5000, ("domanda",), padrone=0),  # la porta la apre Docker, che è root
    "avvisi": Servizio("https://api.telegram.org", {"avviso": ("POST", "/sendMessage")}, 300),
}
# Gettoni di GitHub, che durano poco. La chiave qui è solo quella per CHIEDERLI a chi li fa, fuori da questa macchina.
GETTONI = {"github-progetto": 60, "github-copia": 60, "github-cassetta": 60}
APRE_FREELLMAPI = "apri-freellmapi"  # la chiave con cui FreeLLMAPI legge le sue: la riceve solo lui, dal tubo
TETTO_TUBO = 10
NOMI = (*SERVIZI, *GETTONI, APRE_FREELLMAPI)


NON_AMMESSO = "modello non ammesso"


class Rifiuto(RuntimeError):
    """Il portachiavi dice di no. Il testo è per la casa: non contiene mai una chiave."""


class Estraneo(Rifiuto):
    """Sulla porta di un servizio di questa macchina c'è qualcun altro: la chiave non parte."""


def _adesso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _registra(testo: str) -> None:
    print(f"{_adesso()} {testo}", flush=True)


# --- la cassaforte: il file criptato ----------------------------------------------------------------------------------

def _b64(dato: bytes) -> str:
    return base64.b64encode(dato).decode("ascii")


def _scrivi(foglio: Path, testo: str) -> None:
    """Tutto o niente, leggibile solo dal suo padrone, che è il padrone della cartella (non root che lancia il comando)."""
    provvisorio = foglio.with_name(f".{foglio.name}.{secrets.token_hex(4)}")
    numero = os.open(provvisorio, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(numero, "w", encoding="utf-8") as aperto:
        cartella = foglio.parent.stat()
        if os.geteuid() == 0:
            os.fchown(aperto.fileno(), cartella.st_uid, cartella.st_gid)
        aperto.write(testo)
        aperto.flush()
        os.fsync(aperto.fileno())
    provvisorio.replace(foglio)


def _maestra(parola: str, sale: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    return Scrypt(salt=sale, length=32, n=FORZA, r=8, p=1).derive(parola.encode("utf-8"))


def _legame(nome: str, voce: dict[str, Any]) -> bytes:
    """Lega il valore al suo nome e alle sue date: chi sposta una riga o cambia una scadenza rompe il sigillo."""
    return json.dumps([nome, voce.get("messa"), voce.get("scade")]).encode("utf-8")


class Cassaforte:
    """Il file delle chiavi. `apri` dà la chiave maestra; senza quella ogni valore è illeggibile."""

    def __init__(self, dati: Path):
        self.foglio = dati / CASSAFORTE

    def _leggi(self) -> dict[str, Any]:
        try:
            dato = json.loads(self.foglio.read_text(encoding="utf-8"))
            if isinstance(dato["chiavi"], dict) and isinstance(dato["sale"], str) and isinstance(dato["prova"], dict):
                return dato
        except FileNotFoundError:
            raise Rifiuto("la cassaforte non c'è ancora: si fa con «crea»") from None
        except (OSError, ValueError, KeyError, TypeError):
            pass
        raise Rifiuto("la cassaforte non si legge o è rovinata")

    @staticmethod
    def _chiudi(maestra: bytes, nome: str, valore: str, scade: str | None) -> dict[str, Any]:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        voce: dict[str, Any] = {"messa": _adesso()[:10], "scade": scade}
        numero = secrets.token_bytes(12)
        voce["dato"] = _b64(numero + AESGCM(maestra).encrypt(numero, valore.encode("utf-8"), _legame(nome, voce)))
        return voce

    @staticmethod
    def _svela(maestra: bytes, nome: str, voce: dict[str, Any]) -> str:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        try:
            dato = base64.b64decode(voce["dato"], validate=True)
            return AESGCM(maestra).decrypt(dato[:12], dato[12:], _legame(nome, voce)).decode("utf-8")
        except (InvalidTag, ValueError, KeyError, TypeError):
            raise Rifiuto(f"la chiave «{nome}» non si apre: parola sbagliata o file cambiato") from None

    def crea(self, parola: str) -> None:
        if self.foglio.exists():
            raise Rifiuto("la cassaforte c'è già: non la rifaccio, le chiavi dentro si perderebbero")
        if len(parola.strip()) < PAROLA_MINIMA:
            raise Rifiuto(f"parola troppo corta: servono almeno {PAROLA_MINIMA} caratteri, per esempio cinque parole a caso")
        sale = secrets.token_bytes(16)
        maestra = _maestra(parola, sale)
        _scrivi(self.foglio, json.dumps({"sale": _b64(sale), "prova": self._chiudi(maestra, "prova", "giusta", None), "chiavi": {}}))

    def apri(self, parola: str) -> bytes:
        dato = self._leggi()
        maestra = _maestra(parola, base64.b64decode(dato["sale"]))
        self._svela(maestra, "prova", dato["prova"])
        return maestra

    def metti(self, maestra: bytes, nome: str, valore: str, scade: str | None = None) -> None:
        if nome not in NOMI:
            raise Rifiuto(f"nome sconosciuto. I nomi sono: {', '.join(NOMI)}")
        if not valore or any(c.isspace() and c != " " for c in valore):
            raise Rifiuto("valore vuoto o su più righe")
        dato = self._leggi()
        self._svela(maestra, "prova", dato["prova"])
        dato["chiavi"][nome] = self._chiudi(maestra, nome, valore, scade)
        _scrivi(self.foglio, json.dumps(dato))

    def togli(self, nome: str) -> None:
        dato = self._leggi()
        if dato["chiavi"].pop(nome, None) is None:
            raise Rifiuto(f"la chiave «{nome}» non c'è")
        _scrivi(self.foglio, json.dumps(dato))

    def valore(self, maestra: bytes, nome: str) -> str:
        voce = self._leggi()["chiavi"].get(nome)
        if voce is None:
            raise Rifiuto(f"la chiave «{nome}» non c'è ancora")
        testo = self._svela(maestra, nome, voce)
        if voce["scade"] and voce["scade"] < _adesso()[:10]:
            raise Rifiuto(f"la chiave «{nome}» è scaduta il {voce['scade']}")
        return testo

    def elenco(self) -> list[dict[str, Any]]:
        """Solo nomi e date."""
        return [{"nome": nome, "messa": voce.get("messa"), "scade": voce.get("scade")}
                for nome, voce in sorted(self._leggi()["chiavi"].items())]


# --- le regole: le scrive solo Titolare, da amministratore -------------------------------------------------------------

@dataclass(frozen=True)
class Regole:
    uid_casa: int
    modelli: frozenset[str] = frozenset()
    gettoni: str = ""             # indirizzo di chi fa i gettoni di GitHub, fuori da questa macchina
    interruttore: str = ""        # il file di «Ferma tutto» (O15)
    esca: str = ""                # un file con una chiave finta: nessun programma della casa lo legge
    esca_impronta: str = ""       # sha256 della chiave finta


def leggi_regole(foglio: Path) -> Regole:
    """Se una voce è sbagliata o sconosciuta non si parte: meglio fermi che con una regola in meno."""
    try:
        dato = json.loads(foglio.read_text(encoding="utf-8"))
        if not isinstance(modelli := dato.get("modelli", []), list):
            raise TypeError
        dato["modelli"] = frozenset(modelli)
        regole = Regole(**dato)
    except (OSError, ValueError, TypeError, AttributeError) as errore:
        raise Rifiuto(f"le regole non si leggono ({type(errore).__name__})") from None
    testi = (regole.gettoni, regole.interruttore, regole.esca, regole.esca_impronta, *regole.modelli)
    if type(regole.uid_casa) is not int or regole.uid_casa <= 0 or not all(isinstance(t, str) for t in testi):
        raise Rifiuto("le regole hanno una voce sbagliata")
    if regole.gettoni and not regole.gettoni.startswith("https://"):
        raise Rifiuto("chi fa i gettoni deve stare dietro un indirizzo https")
    return regole


# --- la rete ----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Risposta:
    codice: int
    testate: dict[str, str]
    corpo: bytes


def chi_ascolta(porta: int) -> set[tuple[int, str]]:
    """Chi può ricevere una chiamata a 127.0.0.1 su questa porta: (utente, numero della sua linea), detti da Linux."""
    trovati = set()
    for foglio in ASCOLTI:
        try:
            righe = foglio.read_text(encoding="ascii").splitlines()[1:]
        except FileNotFoundError:
            if foglio == ASCOLTI[0]:
                raise  # senza elenco non si sa chi c'è: la domanda non parte
            continue   # IPv6 spento
        for voci in map(str.split, righe):
            posto, _, numero = voci[1].partition(":")
            # 0A = in attesa di chiamate; gli indirizzi: tutti, 127.0.0.1, e 127.0.0.1 scritto alla maniera di IPv6
            if voci[3] == "0A" and int(numero, 16) == porta and (not posto.strip("0") or posto in (
                    "0100007F", "0000000000000000FFFF00000100007F")):
                trovati.add((int(voci[7]), voci[9]))
    return trovati


def _solo_lui(porta: int, padrone: int) -> set[tuple[int, str]]:
    """Chi ascolta, se è soltanto il padrone giusto. Se non c'è nessuno il servizio è spento, e non è un allarme."""
    presenti = chi_ascolta(porta)
    if not presenti:
        raise ConnectionRefusedError
    if any(utente != padrone for utente, _ in presenti):
        raise Estraneo("al posto del servizio risponde qualcun altro")
    return presenti


def chiama(metodo: str, indirizzo: str, testate: dict[str, str], corpo: bytes | None, attesa: float,
           padrone: int | None = None) -> Risposta:
    """Una richiesta sola, all'indirizzo dato: niente rimandi ad altri siti e niente «proxy» presi dall'ambiente.

    Con `padrone` guarda chi c'è dall'altra parte prima di mandare qualsiasi cosa. Lo guarda due volte, prima e dopo essersi
    collegato: se è sempre la stessa linea, anche il collegamento è con lei."""
    pezzi = urllib.parse.urlsplit(indirizzo)
    tipo = http.client.HTTPSConnection if pezzi.scheme == "https" else http.client.HTTPConnection
    linea = tipo(pezzi.netloc, timeout=attesa)
    try:
        if padrone is not None:
            porta = pezzi.port or 80
            prima = _solo_lui(porta, padrone)
            linea.connect()
            if _solo_lui(porta, padrone) != prima:
                raise Estraneo("il servizio è cambiato mentre lo chiamavo")
        linea.request(metodo, pezzi.path + (f"?{pezzi.query}" if pezzi.query else ""), body=corpo, headers=testate)
        risposta = linea.getresponse()
        dato = risposta.read(CORPO_MASSIMO + 1)
        if len(dato) > CORPO_MASSIMO:
            raise OSError("risposta troppo grande")
        return Risposta(risposta.status, {n: v for n in RESTITUITE if (v := risposta.getheader(n))}, dato)
    finally:
        linea.close()


@dataclass(frozen=True)
class Biglietto:
    servizio: str
    azione: str
    modello: str
    scade: float


@dataclass(frozen=True)
class Gettone:
    nome: str
    valore: str
    scade: float


# --- il portachiavi ---------------------------------------------------------------------------------------------------

class Portachiavi:
    def __init__(self, dati: Path, regole: Regole, rete: Callable[..., Risposta] = chiama,
                 orologio: Callable[[], float] = time.time, registra: Callable[[str], None] = _registra):
        self.dati, self.regole, self.rete, self.orologio, self.registra = dati, regole, rete, orologio, registra
        self.cassaforte = Cassaforte(dati)
        self._maestra: bytes | None = None
        self._biglietti: dict[str, Biglietto] = {}
        self._gettoni: dict[str, Gettone] = {}
        self._rifiuti: list[float] = []
        self._in_sospeso: dict[str, str] = {}  # avvisi non ancora partiti: li riprova la guardia
        self._riprova = 0.0
        self._chiuso = threading.RLock()
        self._esca_letta = self._segno_esca()

    # -- acceso o spento

    def _casa_ferma(self) -> bool:
        """«Ferma tutto» (O15). Come là: file che manca = accesa; file che non si legge o dice altro = ferma."""
        if not self.regole.interruttore:
            return False
        foglio = Path(self.regole.interruttore)
        try:
            # il foglio lo scrive la casa: un tubo o un file enorme al suo posto non devono tenere fermo il portachiavi
            numero = os.open(foglio, os.O_RDONLY | os.O_NONBLOCK)
            try:
                if not stat.S_ISREG(os.fstat(numero).st_mode):
                    return True
                return os.read(numero, 64).decode("utf-8").strip().lower() != "acceso"
            finally:
                os.close(numero)
        except FileNotFoundError:
            return foglio.is_symlink() or not foglio.parent.is_dir()
        except (OSError, ValueError):
            return True

    def _spenta(self) -> str:
        """Spenta apposta, da «spegni» o da «Ferma tutto»: qui la parola non basta."""
        if os.path.lexists(self.dati / SPENTO):
            return "le chiavi sono spente: le riaccende Titolare"
        if self._casa_ferma():
            return "la casa è ferma con «Ferma tutto»"
        return ""

    def perche_fermo(self) -> str:
        if motivo := self._spenta():
            return motivo
        return "" if self._maestra else "le chiavi sono chiuse: Titolare deve scrivere la parola"

    def _aperta(self) -> bytes:
        if motivo := self.perche_fermo():
            raise Rifiuto(motivo)
        if (maestra := self._maestra) is None:  # spenta proprio adesso
            raise Rifiuto("le chiavi sono chiuse")
        return maestra

    def apri(self, parola: str) -> str:
        if motivo := self._spenta():
            raise Rifiuto(motivo)
        maestra = self.cassaforte.apri(parola)
        with self._chiuso:
            self._maestra = maestra
        self.registra("chiavi aperte")
        return "chiavi aperte"

    def _lascia_tutto(self) -> int:
        """Dimentica la chiave maestra e i biglietti e spegne i gettoni. Dice quanti gettoni non si sono spenti."""
        with self._chiuso:
            self._maestra = None
            self._biglietti.clear()
            gettoni, self._gettoni = list(self._gettoni.values()), {}
        return sum(not self._revoca(gettone) for gettone in gettoni)

    def spegni(self) -> str:
        scritto = True
        try:
            _scrivi(self.dati / SPENTO, f"spente il {_adesso()}\n")
        except OSError:
            scritto = False
        rimasti = self._lascia_tutto()
        self.registra("chiavi spente")
        coda = f" Attenzione: {rimasti} gettoni di GitHub non hanno risposto, si spengono da soli entro un'ora." if rimasti else ""
        if not scritto:
            coda += " Attenzione: non riesco a scriverlo sul disco, dopo un riavvio la parola le riaprirebbe."
        return "chiavi spente." + coda

    def riaccendi(self) -> str:
        (self.dati / SPENTO).unlink(missing_ok=True)
        self.registra("spegnimento tolto")
        return "spegnimento tolto: adesso serve «apri»"

    # -- conti e avvisi

    def _conti(self) -> dict[str, Any]:
        """I conti di oggi. Un foglio rovinato non vale zero: vale «fermo», se no si azzererebbe il tetto."""
        oggi = datetime.fromtimestamp(self.orologio(), timezone.utc).strftime("%Y-%m-%d")
        try:
            dato = json.loads((self.dati / CONTI).read_text(encoding="utf-8"))
            if dato["giorno"] == oggi:
                return {"giorno": oggi, "fatte": {str(k): int(v) for k, v in dato["fatte"].items()}, "avvisati": list(dato["avvisati"])}
            if not isinstance(dato["giorno"], str):
                raise TypeError
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise Rifiuto("il foglio dei conti è rovinato: mi fermo") from None
        return {"giorno": oggi, "fatte": {}, "avvisati": []}

    def _conta(self, nome: str, tetto: int) -> None:
        with self._chiuso:
            conti = self._conti()
            fatte = conti["fatte"].get(nome, 0)
            if fatte < tetto:
                conti["fatte"][nome] = fatte + 1
                _scrivi(self.dati / CONTI, json.dumps(conti))
                return
        self.avvisa(f"tetto-{nome}", f"«{nome}» ha finito le domande di oggi ({tetto}). Riparte domani.")
        raise Rifiuto(f"tetto di oggi raggiunto per «{nome}»")

    def avvisa(self, segno: str, testo: str) -> None:
        """Un avviso solo al giorno per ogni motivo. Se non parte resta in sospeso e lo riprova la guardia."""
        self.registra(f"AVVISO {testo}")
        self._in_sospeso[segno] = testo
        self._manda_avviso(segno, testo)

    def _manda_avviso(self, segno: str, testo: str) -> None:
        try:
            maestra = self._maestra
            if maestra is None:
                return
            if not self._segna_avviso(segno, True):
                self._in_sospeso.pop(segno, None)
                return
            partito = self._telegram(self.cassaforte.valore(maestra, "avvisi"), f"🔑 Portachiavi di Oracle\n{testo}").codice == 200
        except (Rifiuto, OSError, http.client.HTTPException) as errore:
            self.registra(f"avviso non partito ({type(errore).__name__})")
            partito = False
        if partito:
            self._in_sospeso.pop(segno, None)
        else:
            with contextlib.suppress(Rifiuto, OSError):
                self._segna_avviso(segno, False)
            self._in_sospeso[segno] = testo  # anche se un'altra richiesta uguale, intanto, l'aveva creduto partito

    def _segna_avviso(self, segno: str, mandato: bool) -> bool:
        """Scrive se l'avviso di oggi è partito. False se era già scritto così."""
        with self._chiuso:
            conti = self._conti()
            if (segno in conti["avvisati"]) == mandato:
                return False
            conti["avvisati"] = [*conti["avvisati"], segno] if mandato else [s for s in conti["avvisati"] if s != segno]
            _scrivi(self.dati / CONTI, json.dumps(conti))
            return True

    def _telegram(self, chiave: str, testo: str) -> Risposta:
        """La chiave degli avvisi è «gettone chat»: la chat la mette il portachiavi, chi chiede non la sceglie."""
        gettone, _, chat = chiave.partition(" ")
        return self.rete("POST", f"{SERVIZI['avvisi'].base}/bot{gettone}/sendMessage", {"Content-Type": "application/json"},
                         json.dumps({"chat_id": chat, "text": testo[:3500]}).encode("utf-8"), ATTESA_CORTA)

    def rifiutato(self, motivo: str) -> None:
        """Ogni no si scrive; tanti no in poco tempo sono un uso strano."""
        self.registra(f"rifiutato: {motivo}")
        adesso = self.orologio()
        with self._chiuso:
            self._rifiuti = [q for q in self._rifiuti if q > adesso - FINESTRA][-RIFIUTI_STRANI:] + [adesso]
            tanti = len(self._rifiuti) >= RIFIUTI_STRANI
        if tanti:
            self.avvisa("strano", "Uso strano: tante richieste rifiutate in pochi minuti. Se non sai perché, spegni le chiavi.")

    # -- biglietti

    def biglietto(self, servizio: str, azione: str, modello: str = "") -> str:
        self._aperta()
        voce = SERVIZI.get(servizio)
        if voce is None or azione not in voce.azioni:
            raise Rifiuto("richiesta fuori elenco")
        if azione in voce.con_modello and modello not in self.regole.modelli:
            raise Rifiuto(NON_AMMESSO)
        if azione not in voce.con_modello and modello:
            raise Rifiuto("questa richiesta non vuole un modello")
        segno = secrets.token_urlsafe(32)
        adesso = self.orologio()
        with self._chiuso:
            self._biglietti = {k: b for k, b in self._biglietti.items() if b.scade > adesso}
            if len(self._biglietti) >= BIGLIETTI_VIVI:
                raise Rifiuto("troppi biglietti non usati")
            self._biglietti[segno] = Biglietto(servizio, azione, modello, adesso + VITA_BIGLIETTO)
        return segno

    def inoltra(self, metodo: str, percorso: str, segno: str, corpo: bytes) -> Risposta:
        """Fa la domanda vera. Il biglietto si brucia appena si presenta, anche se poi la risposta è no."""
        if self.regole.esca_impronta and hashlib.sha256(segno.encode("utf-8", "replace")).hexdigest() == self.regole.esca_impronta:
            self.avvisa("esca", "Qualcuno ha usato la chiave finta. Se non sei stato tu, spegni le chiavi.")
            raise Rifiuto("biglietto non valido")
        with self._chiuso:
            buono = self._biglietti.pop(segno, None)
        if buono is None or buono.scade <= self.orologio():
            raise Rifiuto("biglietto non valido, già usato o scaduto")
        maestra = self._aperta()
        servizio = SERVIZI[buono.servizio]
        voluto, strada = servizio.azioni[buono.azione]
        if (metodo, percorso) != (voluto, f"/{buono.servizio}{strada}"):
            raise Rifiuto("biglietto usato per un'altra cosa")
        dato = self._controlla_corpo(buono, corpo) if metodo == "POST" else None
        chiave = self.cassaforte.valore(maestra, buono.servizio)
        self._conta(buono.servizio, servizio.tetto)
        try:
            if buono.servizio == "avvisi":
                risposta = self._telegram(chiave, str((dato or {}).get("text", "")))
            else:
                risposta = self.rete(metodo, servizio.base + strada, {"Authorization": f"Bearer {chiave}", "Content-Type": "application/json"},
                                     None if dato is None else json.dumps(dato).encode("utf-8"), ATTESA_MODELLI,
                                     padrone=servizio.padrone)
        except Estraneo:
            self.avvisa("estraneo", "Qualcuno si è messo al posto di FreeLLMAPI. La chiave non è partita. "
                                    "Se non stavi lavorando tu sulla macchina, spegni le chiavi.")
            raise
        except (OSError, http.client.HTTPException) as errore:
            self.registra(f"{buono.servizio} non risponde ({type(errore).__name__})")
            return Risposta(502, {"Content-Type": "application/json"}, b'{"error":{"message":"il servizio non risponde"}}')
        self.registra(f"{buono.servizio}/{buono.azione} {buono.modello} -> {risposta.codice}")
        return _senza_chiave(risposta, chiave)

    @staticmethod
    def _controlla_corpo(buono: Biglietto, corpo: bytes) -> dict[str, Any]:
        """Il corpo si riscrive da capo: quello che parte è proprio quello che è stato guardato."""
        try:
            dato = json.loads(corpo)
        except ValueError:
            dato = None
        if not isinstance(dato, dict):
            raise Rifiuto("domanda scritta male")
        # senza modello ammesso («immagine») nemmeno nominarne uno: lo sceglie FreeLLMAPI
        if dato.get("model", "") != buono.modello or "models" in dato:
            raise Rifiuto("biglietto usato per un altro modello")
        return dato

    # -- gettoni di GitHub

    def gettone(self, nome: str) -> dict[str, Any]:
        """Un gettone che dura poco, chiesto a chi li fa fuori da qui. Chi lo prende lo restituisce con `rendi`."""
        maestra = self._aperta()
        if nome not in GETTONI:
            raise Rifiuto("gettone fuori elenco")
        if not self.regole.gettoni:
            raise Rifiuto("nessuno fa ancora i gettoni di GitHub")
        self._butta_scaduti()
        with self._chiuso:
            if len(self._gettoni) >= GETTONI_VIVI:
                raise Rifiuto("troppi gettoni non restituiti")
        chiave = self.cassaforte.valore(maestra, nome)
        self._conta(nome, GETTONI[nome])
        try:
            risposta = self.rete("POST", self.regole.gettoni, {"Authorization": f"Bearer {chiave}", "Content-Type": "application/json"},
                                 json.dumps({"nome": nome}).encode("utf-8"), ATTESA_CORTA)
            dato = json.loads(risposta.corpo) if risposta.codice in (200, 201) else {}
            valore, fine = dato["token"], datetime.fromisoformat(dato["expires_at"].replace("Z", "+00:00")).timestamp()
            if not isinstance(valore, str) or not valore or not self.orologio() + ORLO < fine <= self.orologio() + 3700:
                raise ValueError
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
            self.avvisa("gettoni", "Chi fa i gettoni di GitHub non risponde bene: i lavori che li usano sono fermi.")
            raise Rifiuto("chi fa i gettoni non risponde bene") from None
        segno, preso = secrets.token_urlsafe(16), Gettone(nome, valore, fine)
        with self._chiuso:
            ancora_aperte = self._maestra is not None and not self.perche_fermo() and len(self._gettoni) < GETTONI_VIVI
            if ancora_aperte:
                self._gettoni[segno] = preso
        if not ancora_aperte:  # spente mentre si aspettava la risposta: il gettone non esce
            self._revoca(preso)
            raise Rifiuto(self.perche_fermo() or "troppi gettoni non restituiti")
        self.registra(f"gettone {nome} dato")
        return {"gettone": valore, "segno": segno, "scade": fine}

    def _revoca(self, gettone: Gettone) -> bool:
        try:
            codice = self.rete("DELETE", GITHUB, {"Authorization": f"Bearer {gettone.valore}", "Accept": "application/vnd.github+json",
                                                  "User-Agent": "portachiavi"}, None, ATTESA_CORTA).codice
        except (OSError, http.client.HTTPException):
            codice = 0
        spento = codice in (204, 401)  # 401: era già spento o scaduto
        self.registra(f"gettone {gettone.nome} {'spento' if spento else 'NON spento, scade da solo'}")
        return spento

    def rendi(self, segno: str) -> str:
        with self._chiuso:
            gettone = self._gettoni.pop(segno, None)
        if gettone is None:
            raise Rifiuto("gettone sconosciuto o già restituito")
        return "gettone spento" if self._revoca(gettone) else "gettone non spento: scade da solo entro un'ora"

    def _butta_scaduti(self) -> None:
        adesso = self.orologio()
        with self._chiuso:
            self._gettoni = {k: g for k, g in self._gettoni.items() if g.scade > adesso}

    # -- la guardia, un giro ogni secondo

    def _segno_esca(self) -> float | None:
        if not self.regole.esca:
            return None
        try:
            return os.stat(self.regole.esca).st_atime
        except OSError:
            return -1.0

    def giro(self) -> None:
        letta = self._segno_esca()
        if letta != self._esca_letta:
            self._esca_letta = letta
            self.avvisa("esca", "Qualcuno ha aperto o spostato il file della chiave finta. Se non sei stato tu, spegni le chiavi.")
        if self._maestra is not None and (motivo := self._spenta()):
            self._lascia_tutto()
            self.registra(f"chiavi chiuse: {motivo}")
        if self._in_sospeso and self._maestra is not None and not 0 <= self.orologio() - self._riprova < 60:
            self._riprova = self.orologio()
            for segno, testo in list(self._in_sospeso.items()):
                self._manda_avviso(segno, testo)

    def per_freellmapi(self) -> str:
        valore = self.cassaforte.valore(self._aperta(), APRE_FREELLMAPI)
        self._conta(APRE_FREELLMAPI, TETTO_TUBO)
        self.registra("chiave data a FreeLLMAPI")
        return valore

    # -- la porta: chi può chiedere che cosa

    def stato(self) -> dict[str, Any]:
        try:
            chiavi, fatte = self.cassaforte.elenco(), self._conti()["fatte"]
        except Rifiuto as errore:
            return {"fermo": str(errore), "chiavi": [], "oggi": {}}
        return {"fermo": self.perche_fermo(), "chiavi": chiavi, "oggi": fatte,
                "gettoni": [{"nome": g.nome, "scade": g.scade} for g in list(self._gettoni.values())]}

    def rispondi(self, domanda: Any, uid: int) -> dict[str, Any]:
        """Una domanda dalla porta. `uid` lo dice il sistema, non chi chiede."""
        try:
            if uid not in (0, self.regole.uid_casa):
                raise Rifiuto("utente non ammesso")
            if not isinstance(domanda, dict) or not all(isinstance(v, str) for v in domanda.values()):
                raise Rifiuto("domanda scritta male")
            cosa = domanda.get("cosa", "")
            if cosa in ("apri", "riaccendi") and uid != 0:
                raise Rifiuto("questo lo può fare solo Titolare, da amministratore")
            if cosa == "apri":
                return {"ok": self.apri(domanda.get("parola", ""))}
            if cosa == "riaccendi":
                return {"ok": self.riaccendi()}
            if cosa == "stato":
                return {"ok": self.stato()}
            if cosa == "spegni":
                return {"ok": self.spegni()}
            if cosa == "biglietto":
                return {"ok": self.biglietto(domanda.get("servizio", ""), domanda.get("azione", ""), domanda.get("modello", ""))}
            if cosa == "gettone":
                return {"ok": self.gettone(domanda.get("nome", ""))}
            if cosa == "rendi":
                return {"ok": self.rendi(domanda.get("segno", ""))}
            raise Rifiuto("domanda fuori elenco")
        except Rifiuto as motivo:
            self.rifiutato(str(motivo))
            return {"no": str(motivo)}
        except OSError as errore:
            self.registra(f"errore del disco ({type(errore).__name__})")
            return {"no": "il portachiavi ha un problema col disco"}


def _senza_chiave(risposta: Risposta, chiave: str) -> Risposta:
    """Se il servizio ripete la chiave nella risposta (succede negli errori), non arriva alla casa."""
    pezzi = [chiave, chiave.partition(" ")[0]]
    corpo, testate = risposta.corpo, dict(risposta.testate)
    for pezzo in pezzi:
        corpo = corpo.replace(pezzo.encode("utf-8"), b"***")
        testate = {n: v.replace(pezzo, "***") for n, v in testate.items()}
    return Risposta(risposta.codice, testate, corpo)


# --- le due porte: il file per chiedere i biglietti, la rete interna per usarli ---------------------------------------

def chi_chiama(linea: socket.socket) -> int:
    """Il numero dell'utente dall'altra parte, detto dal sistema (solo Linux: altrove nessuno è ammesso)."""
    opzione = getattr(socket, "SO_PEERCRED", None)
    if opzione is None:
        return -1
    _, uid, _ = struct.unpack("3i", linea.getsockopt(socket.SOL_SOCKET, opzione, struct.calcsize("3i")))
    return uid


def _porta(portachiavi: Portachiavi, foglio: Path) -> socketserver.ThreadingUnixStreamServer:
    class Sportello(socketserver.StreamRequestHandler):
        timeout = 30

        def handle(self) -> None:
            uid = chi_chiama(self.connection)
            try:
                domanda = json.loads(self.rfile.readline(65536))
            except (OSError, ValueError):
                domanda = None
            with contextlib.suppress(OSError):  # chi ha chiesto se n'è andato
                self.wfile.write(json.dumps(portachiavi.rispondi(domanda, uid)).encode("utf-8") + b"\n")

    class Porta(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    foglio.unlink(missing_ok=True)
    porta = Porta(str(foglio), Sportello)
    foglio.chmod(0o666)  # tutti bussano, ma `rispondi` guarda chi è
    return porta


def _sportello_http(portachiavi: Portachiavi, numero: int) -> http.server.ThreadingHTTPServer:
    class Sportello(http.server.BaseHTTPRequestHandler):
        timeout = 60
        server_version, sys_version = "portachiavi", ""

        def _passa(self) -> None:
            try:
                lungo = self.headers.get("Content-Length") or "0"
                if not re.fullmatch(r"[0-9]{1,9}", lungo) or int(lungo) > CORPO_MASSIMO or self.headers.get("Transfer-Encoding"):
                    raise Rifiuto("domanda troppo grande o scritta male")
                risposta = portachiavi.inoltra(self.command, self.path, (self.headers.get("Authorization") or "").removeprefix("Bearer "),
                                               self.rfile.read(int(lungo)))
            except Rifiuto as motivo:
                portachiavi.rifiutato(str(motivo))
                risposta = Risposta(403, {"Content-Type": "application/json"}, json.dumps({"error": {"message": f"portachiavi: {motivo}"}}).encode("utf-8"))
            except OSError as errore:
                portachiavi.registra(f"errore ({type(errore).__name__})")
                risposta = Risposta(503, {}, b"")
            with contextlib.suppress(OSError):
                self.send_response(risposta.codice)
                for nome, valore in risposta.testate.items():
                    self.send_header(nome, valore)
                self.send_header("Content-Length", str(len(risposta.corpo)))
                self.end_headers()
                self.wfile.write(risposta.corpo)

        do_GET = do_POST = _passa  # noqa: N815 - i nomi li vuole la libreria

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - il nome lo vuole la libreria
            """Zitto: nella riga ci sarebbe l'indirizzo. Quello che serve lo scrive il portachiavi."""

    return http.server.ThreadingHTTPServer(("127.0.0.1", numero), Sportello)


def riempi_tubo(portachiavi: Portachiavi, tubo: Path) -> bool:
    """Se FreeLLMAPI sta aspettando la sua chiave, gliela dà. Il valore passa in memoria e non tocca mai il disco."""
    if portachiavi.perche_fermo():
        return False
    try:
        numero = os.open(tubo, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:  # nessuno aspetta
        return False
    try:
        os.write(numero, portachiavi.per_freellmapi().encode("utf-8") + b"\n")
        return True
    except (Rifiuto, OSError) as motivo:
        portachiavi.rifiutato(f"tubo di FreeLLMAPI: {motivo}")
        return False
    finally:
        os.close(numero)


def _chiudi_la_memoria() -> None:
    """Niente foto della memoria del programma (PR_SET_DUMPABLE = 4), nemmeno per un altro programma dello stesso utente."""
    if sys.platform == "linux":
        ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)


@contextlib.contextmanager
def acceso(portachiavi: Portachiavi, porta: Path, numero_http: int, tubo: Path | None) -> Iterator[int]:
    """Tiene aperte le due porte e fa i giri di guardia. Dà il numero della porta di rete."""
    if tubo is not None and not tubo.is_fifo():
        os.mkfifo(tubo, 0o600)
    porte = (_porta(portachiavi, porta), _sportello_http(portachiavi, numero_http))
    fine = threading.Event()

    def guardia() -> None:
        while not fine.wait(OGNI):
            try:
                portachiavi.giro()
                if tubo is not None:
                    riempi_tubo(portachiavi, tubo)
            except Exception as errore:  # noqa: BLE001 - la guardia non deve mai morire in silenzio
                portachiavi.registra(f"giro di guardia caduto ({type(errore).__name__})")

    fili = [threading.Thread(target=p.serve_forever, daemon=True) for p in porte] + [threading.Thread(target=guardia, daemon=True)]
    for filo in fili:
        filo.start()
    try:
        yield porte[1].server_address[1]
    finally:
        fine.set()
        for p in porte:
            p.shutdown()
            p.server_close()


class RispostaNo(Rifiuto):
    """La domanda è arrivata, ma la risposta è un errore: del portachiavi o del servizio."""

    def __init__(self, risposta: Risposta):
        self.risposta = risposta
        try:
            testo = str(json.loads(risposta.corpo)["error"]["message"])
        except (ValueError, KeyError, TypeError):
            testo = "nessun motivo"
        super().__init__(f"errore {risposta.codice}: {testo[:300]}")


# --- per la casa: chiedere ---------------------------------------------------------------------------------------------

def chiedi(domanda: dict[str, str], porta: Path = PORTA_CASA, attesa: float = 60) -> Any:
    """Una domanda alla porta. Solleva Rifiuto se la risposta è no o se il portachiavi non c'è."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as linea:
            linea.settimeout(attesa)
            linea.connect(str(porta))
            linea.sendall(json.dumps(domanda).encode("utf-8") + b"\n")
            with linea.makefile("rb") as risposta:
                dato = json.loads(risposta.readline())
    except (OSError, ValueError) as errore:
        raise Rifiuto(f"il portachiavi non risponde ({type(errore).__name__})") from None
    if "ok" not in dato:
        raise Rifiuto(dato.get("no", "risposta sconosciuta"))
    return dato["ok"]


def c_e() -> bool:
    """Vero se su questa macchina le chiavi le tiene il portachiavi, anche se adesso è fermo: allora si passa solo da lui."""
    return any(os.path.lexists(posto) for posto in INSTALLATO)


def indirizzo_modelli() -> str:
    return f"http://127.0.0.1:{PORTA_HTTP}/modelli"


def biglietto_modelli(azione: str, modello: str = "") -> str:
    """Un biglietto per una domanda sola ai modelli. Solleva Rifiuto se il portachiavi dice di no o non c'è."""
    return chiedi({"cosa": "biglietto", "servizio": "modelli", "azione": azione, "modello": modello}, PORTA_CASA)


def chiedi_ai_modelli(azione: str, corpo: bytes | None = None, attesa: float = 60) -> Risposta:
    """Un biglietto e la sua domanda (quelle che non nominano un modello). Solleva Rifiuto se il portachiavi dice di no."""
    metodo, strada = SERVIZI["modelli"].azioni[azione]
    testate = {"Authorization": f"Bearer {biglietto_modelli(azione)}", "Content-Type": "application/json"}
    try:
        risposta = chiama(metodo, indirizzo_modelli() + strada, testate, corpo, attesa)
    except (OSError, http.client.HTTPException) as errore:
        raise Rifiuto(f"il portachiavi non risponde ({type(errore).__name__})") from None
    if risposta.codice >= 400:
        raise RispostaNo(risposta)
    return risposta


@contextlib.contextmanager
def gettone_per_un_lavoro(nome: str, porta: Path = PORTA_CASA) -> Iterator[str]:
    """Il gettone di GitHub per un lavoro solo: alla fine si spegne, anche se il lavoro cade."""
    dato = chiedi({"cosa": "gettone", "nome": nome}, porta)
    try:
        yield dato["gettone"]
    finally:
        with contextlib.suppress(Rifiuto):  # scade da solo entro un'ora
            chiedi({"cosa": "rendi", "segno": dato["segno"]}, porta)


# --- i testi per installarlo ------------------------------------------------------------------------------------------

# @RUNS@ e @UID@ li riempie `fogli_per`, chiedendoli al sistema
FOGLI = {
    "/etc/systemd/system/portachiavi.service": """[Unit]
Description=Portachiavi della casa (O39)
After=network-online.target
Wants=network-online.target
Before=docker.service

[Service]
User=portachiavi
ExecStart=/usr/bin/python3 -I /opt/portachiavi/portachiavi.py servi
Restart=always
RestartSec=5
StateDirectory=portachiavi
StateDirectoryMode=0700
RuntimeDirectory=portachiavi portachiavi-freellmapi
RuntimeDirectoryPreserve=yes
# La memoria non va mai sul disco
LimitCORE=0
MemorySwapMax=0
MemoryMax=1G
NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectHome=tmpfs
BindReadOnlyPaths=-@RUNS@
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
RestrictNamespaces=yes
LockPersonality=yes
SystemCallArchitectures=native
UMask=0077

[Install]
WantedBy=multi-user.target
""",
    "/etc/portachiavi/regole.json": """{"uid_casa": "@UID@",
 "modelli": [],
 "gettoni": "",
 "interruttore": "@RUNS@/ferma-tutto.txt",
 "esca": "",
 "esca_impronta": ""}
""",
    # FreeLLMAPI aspetta la sua chiave dal tubo: così non sta in un file né nella descrizione del contenitore
    "/etc/portachiavi/docker-compose.portachiavi.yml": """services:
  freellmapi:
    env_file: !reset []
    entrypoint: ["/bin/sh", "-c", "read -r ENCRYPTION_KEY < /chiave/chiave && export ENCRYPTION_KEY && exec docker-entrypoint.sh \\"$$@\\"", "sh"]
    command: ["node", "server/dist/index.js"]
    volumes:
      - /run/portachiavi-freellmapi:/chiave:ro
""",
}


def _modelli_della_casa(foglio: Path) -> list[str]:
    """I modelli gratuiti scritti in model_gateway.py, letti come testo: qui non si esegue niente della casa.

    In più i nomi «servizio:modello» usati per i progetti dei clienti (tools/modelli_ammessi.json, O47)."""
    trovati: set[str] = set()
    for nodo in ast.parse(foglio.read_text(encoding="utf-8")).body:
        if isinstance(nodo, ast.Assign) and any(isinstance(n, ast.Name) and n.id in ("MODEL_CHAIN", "VISION_CHAIN") for n in nodo.targets):
            trovati |= set(ast.literal_eval(nodo.value))
    ammessi = json.loads((foglio.parent / "tools/modelli_ammessi.json").read_text(encoding="utf-8"))
    return sorted(trovati.union(*(servizio["modelli"].values() for servizio in ammessi["servizi"])))


def fogli_per(chi=pwd.getpwnam) -> tuple[int, dict[str, str]]:
    """Il numero dell'utente della casa e i fogli già riempiti con la sua cartella."""
    try:
        casa = chi(UTENTE_CASA)
    except KeyError:
        raise Rifiuto(f"su questa macchina l'utente «{UTENTE_CASA}» non c'è") from None
    if not re.fullmatch(r"/[\w./-]+", casa.pw_dir):
        raise Rifiuto("la cartella dell'utente della casa ha un nome strano")
    runs = f"{casa.pw_dir}/Ai-Software-House/runs"
    return casa.pw_uid, {dove: testo.replace("@RUNS@", runs).replace('"@UID@"', str(casa.pw_uid)) for dove, testo in FOGLI.items()}


def installa(radice: Path = Path("/"), io: Path = Path(__file__).resolve(), esegui=subprocess.run, chi=pwd.getpwnam) -> list[str]:
    """Lo lancia Titolare con sudo, da una copia uguale a main. Le regole già scritte non si toccano; le chiavi mai."""
    if os.geteuid() != 0 and radice == Path("/"):
        raise Rifiuto("per installarlo serve sudo")
    uid, fogli = fogli_per(chi)
    if any(posto.stat().st_uid == uid for posto in (io, *io.parents)):
        raise Rifiuto("questa copia la può riscrivere la casa: parti da una copia nuova di main, in una cartella tua")
    if not _c_e_utente(esegui):
        esegui(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", "portachiavi"], check=True)
    programma = radice / "opt/portachiavi/portachiavi.py"
    testi = {programma: io.read_text(encoding="utf-8")} | {radice / dove.lstrip("/"): testo for dove, testo in fogli.items()}
    fatti = []
    for foglio, testo in testi.items():
        if foglio.name == REGOLE.name:
            if foglio.exists():
                continue
            testo = json.dumps(json.loads(testo) | {"modelli": _modelli_della_casa(io.parent.parent / "model_gateway.py")}, indent=1) + "\n"
        foglio.parent.mkdir(parents=True, exist_ok=True)
        foglio.write_text(testo, encoding="utf-8")
        foglio.chmod(0o644)
        fatti.append(f"scritto {foglio}")
    for comando in (["systemctl", "daemon-reload"], ["systemctl", "enable", "portachiavi"], ["systemctl", "restart", "portachiavi"]):
        esegui(comando, check=True)
    return [*fatti, "Portachiavi acceso, ancora senza chiavi. Adesso: crea, metti, apri."]


def _c_e_utente(esegui) -> bool:
    return esegui(["id", "-u", "portachiavi"], capture_output=True, check=False).returncode == 0


# --- comandi ----------------------------------------------------------------------------------------------------------

def _righe_stato(dato: dict[str, Any]) -> list[str]:
    righe = [f"FERMO: {dato['fermo']}" if dato["fermo"] else "ACCESO: le chiavi si possono usare"]
    for voce in dato["chiavi"]:
        righe.append(f"- {voce['nome']}: messa il {voce['messa']}, " + (f"scade il {voce['scade']}" if voce["scade"] else "senza scadenza"))
    for gettone in dato.get("gettoni", ()):
        righe.append(f"- gettone {gettone['nome']}: si spegne da solo alle {datetime.fromtimestamp(gettone['scade']).strftime('%H:%M')}")
    return righe + [f"Oggi: {nome} {quante}" for nome, quante in sorted(dato["oggi"].items())]


def _data(testo: str) -> str:
    try:
        return datetime.strptime(testo, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise Rifiuto("la data si scrive così: 2027-03-31") from None


def _comando(parole: list[str], dati: Path, porta: Path, nascosto: Callable[[str], str]) -> list[str]:
    cassaforte = Cassaforte(dati)
    match parole:
        case ["crea"]:
            parola = nascosto("Scegli la parola che apre le chiavi (non si vede): ")
            if parola != nascosto("Scrivila di nuovo: "):
                raise Rifiuto("le due parole non sono uguali")
            cassaforte.crea(parola)
            return ["Cassaforte fatta. Tieni la parola in un posto tuo: se la perdi, le chiavi si rimettono da capo."]
        case ["metti", nome] | ["metti", nome, "--scade", _]:
            scade = _data(parole[3]) if len(parole) == 4 else None
            maestra = cassaforte.apri(nascosto("La parola che apre le chiavi: "))
            cassaforte.metti(maestra, nome, nascosto(f"Il valore di «{nome}» (non si vede): ").strip(), scade)
            return [f"Chiave «{nome}» messa."]
        case ["togli", nome]:
            cassaforte.togli(nome)
            return [f"Chiave «{nome}» tolta."]
        case ["apri"]:
            return [chiedi({"cosa": "apri", "parola": nascosto("La parola che apre le chiavi: ")}, porta)]
        case ["spegni" | "riaccendi" as cosa]:
            return [chiedi({"cosa": cosa}, porta)]
        case ["stato"]:
            return _righe_stato(chiedi({"cosa": "stato"}, porta))
        case ["installa"]:
            return installa()
        case ["fogli"]:
            return [f"=== {dove}\n{testo}" for dove, testo in fogli_per()[1].items()]
    raise Rifiuto("uso: portachiavi.py crea | metti <nome> [--scade AAAA-MM-GG] | togli <nome> | apri | riaccendi | stato | spegni | servi | installa | fogli")


def servi(dati: Path = DATI, regole: Path = REGOLE, porta: Path = PORTA_CASA, tubo: Path | None = TUBO,
          numero_http: int = PORTA_HTTP, aspetta: Callable[[], Any] = threading.Event().wait) -> None:
    _chiudi_la_memoria()
    portachiavi = Portachiavi(dati, leggi_regole(regole))
    with acceso(portachiavi, porta, numero_http, tubo):
        portachiavi.registra("portachiavi partito: " + (portachiavi.perche_fermo() or "aperto"))
        aspetta()


def main(parole: list[str] | None = None, dati: Path = DATI, porta: Path = PORTA_CASA,
         nascosto: Callable[[str], str] = getpass.getpass) -> int:
    parole = sys.argv[1:] if parole is None else parole
    try:
        if parole == ["servi"]:
            servi(dati, porta=porta)
            return 0
        print("\n".join(_comando(parole, dati, porta, nascosto)))
        return 0
    except (Rifiuto, OSError, subprocess.SubprocessError) as motivo:
        print(f"No: {motivo}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
