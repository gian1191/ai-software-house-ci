"""Manda su Telegram la checklist di cosa si sta facendo, solo se c'è una novità, senza Claude (ordine O35).

    python -m tools.checklist_lavori            # un giro; lo lancia ogni 10 minuti il servizio
    python -m tools.checklist_lavori --mostra   # la stampa e basta: non manda e non ricorda niente

Guarda soltanto: le richieste aperte e i loro giri (le letture di O24, tools/esito_giro.py), gli ultimi lavori entrati, il
prossimo della fila e che cosa gira sul Mac e sulla macchina Oracle. Ogni riga dice dove. Se la checklist è uguale
all'ultima mandata non manda niente; la ricorda solo se è partita, se no riprova al giro dopo. L'ora si scrive nel
messaggio ma non si confronta: il tempo che passa da solo non è una novità. Lo è un lavoro fermo da mezz'ora, detto una volta.

Quello che non si riesce a leggere è «non so», mai «verde» e mai «ferma». Un lavoro riservato è solo «un lavoro della casa».
La checklist è una sola e la manda un computer solo. Dal Mac legge anche la macchina Oracle, con il collegamento che c'è
già e un comando fisso che non cambia niente; da Linux guarda sé stessa e del Mac non dice nulla, perché non lo vede.
Il messaggio passa da tools/notifica_mac.py: la chiave di Telegram qui non si legge. Sul Mac lo prende lo script di sempre,
che risponde «ok» anche quando Telegram tace: lì è la sua coda a riprovare, non questo programma.
"""
from __future__ import annotations

import contextlib
import fcntl
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from tools import aiutante_richieste, esito_giro, giri_da_oracle, giri_da_soli, notifica_mac, sistema, titoli_pubblici, verde_per_unire
from tools.allinea_copia import leggi_json, scrivi_json
from tools.verde_per_unire import BASE, PRIVATO, NonLetto

REGISTRO = "ai-software-house-checklist.json"
TITOLO = "Checklist dei lavori"
# Lo script del Mac manda subito solo certi titoli: gli altri li conta nel riepilogo orario, e il testo si perde. Questo è uno
# di quelli che partono subito. A Titolare non si mostra: su Telegram la prima riga è quella del testo (tools/telegram_testi.py).
STRADA = "Casa: unioni"
FINE = "Tu: niente"
RIGHE = 10  # più il titolo e la riga «Tu»: 12 in tutto
ENTRATI = 3  # quanti lavori già entrati si nominano
FERMO = 30 * 60  # secondi: un lavoro uguale da così tanto è una novità
FATTO, CORSO, DOPO = "✓", "✱", "○"
RISERVATO = "un lavoro della casa"
PORTINERIA = f"repos/{PRIVATO}/contents/cervello/PORTINERIA.md?ref=cervello"
MACCHINA = "oracle"  # il nome del collegamento ssh che Titolare ha già sul Mac
ATTESA_COMANDO = 40  # secondi
ROMA = ZoneInfo("Europe/Rome")  # l'ora nei nomi dei verdetti

# Fisso e in sola lettura. Dei programmi in corso escono solo le parole CORRE o CODA e un numero: mai la riga intera.
GUARDA = r"""echo INIZIO
ps -u casa -o args= | sed -n -e 's/^bash [^ ]*dentro\.sh \([0-9]\{1,9\}\) .*/CORRE \1/p' -e 's/^.*load_guard run suite -- bash [^ ]*dentro\.sh \([0-9]\{1,9\}\) .*/CODA \1/p'
for f in $(ls -t "$HOME"/prove-unione/verdetti/*.txt 2>/dev/null | head -n 20); do
  echo "VOTO ${f##*/}"
  head -n 6 "$f" | grep -E '^(VERDETTO|META|richiesta|punta)'
done
echo FINE"""
DA_LONTANO = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no",
              "-o", "ClearAllForwardings=yes", MACCHINA, f"sudo -n -H -u casa /bin/sh -c {shlex.quote(GUARDA)}"]
DA_QUI = ["/bin/sh", "-c", GUARDA]
_PYTHON = r"^\S*[Pp]ython\S* (?:-\S+ )*"
SUL_MAC = ((re.compile(_PYTHON + r"\S*start_house\.py\b"), "la casa sta lavorando"),
           (re.compile(_PYTHON + r"tools\.controlli_pubblici pr "), "sta mandando un giro pubblico"),
           (re.compile(_PYTHON + r"tools\.load_guard run "), "prove pesanti in corso o in fila"))
_FILE_VERDETTO = re.compile(r"VOTO ([0-9]{1,9})-([0-9]{8}-[0-9]{4})\.txt")
_SESSIONE = re.compile(r"ai/l([0-9]{1,4})\b")
_ORDINE = re.compile(r"\bordine ([A-Z]{1,2}[0-9]{1,3}[a-z]?)[ ,(]{1,3}sessione L([0-9]{1,4})\b", re.IGNORECASE)
_PROSSIMO = re.compile(r"^- Prossima sessione da aprire: (L[0-9]{1,4}) \(([A-Z]{1,2}[0-9]{1,3}[a-z]?)\)", re.MULTILINE)
_PROMOSSO = re.compile(r"^Promozione da sviluppo ([0-9a-f]{7,40})\b")


@dataclass(frozen=True)
class Voto:
    """L'ultimo verdetto di una prova di unione sulla macchina."""

    verde: bool
    meta: bool
    ramo: str
    punta: str
    quando: datetime


@dataclass(frozen=True)
class Macchina:
    """Che cosa si vede sulla macchina Oracle: numeri delle richieste in prova, in fila, e i verdetti."""

    corre: frozenset[int] = frozenset()
    coda: frozenset[int] = frozenset()
    voti: tuple[tuple[int, Voto], ...] = ()


# --- la macchina Oracle e il Mac ----------------------------------------------------------------------------------

def _uscita(comando: list[str], esegui: Callable) -> str | None:
    """Quello che stampa il comando; None se non riesce. L'errore non si scrive: può nominare indirizzi."""
    try:
        fatto = esegui(comando, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                       timeout=ATTESA_COMANDO, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return fatto.stdout if fatto.returncode == 0 else None


def _voto(righe: list[str], quando: str) -> Voto | None:
    dati = "\n".join(righe)
    ramo = re.search(r"^richiesta: \d+ +ramo: (\S+)$", dati, re.MULTILINE)
    punta = re.search(r"^punta del ramo provata: ([0-9a-f]{40})$", dati, re.MULTILINE)
    esito = re.search(r"^VERDETTO: (VERDE|ROSSO)$", dati, re.MULTILINE)
    if not (ramo and punta and esito):
        return None
    return Voto(esito[1] == "VERDE", "\nMETA" in dati, ramo[1], punta[1], datetime.strptime(quando, "%Y%m%d-%H%M").replace(tzinfo=ROMA))


def macchina(testo: str | None) -> Macchina | None:
    """La risposta della macchina Oracle; None («non so») se manca o non è intera."""
    righe = (testo or "").splitlines()
    if righe[:1] != ["INIZIO"] or righe[-1:] != ["FINE"]:
        return None
    trovati: dict[str, set[int]] = {"CORRE": set(), "CODA": set()}
    voti: dict[int, Voto] = {}
    for posto, riga in enumerate(righe):
        parola, _, resto = riga.partition(" ")
        if parola in trovati and resto.isdecimal():
            trovati[parola].add(int(resto))
        elif nome := _FILE_VERDETTO.fullmatch(riga):
            blocco = []
            for sotto in righe[posto + 1:-1]:
                if sotto.startswith("VOTO "):
                    break
                blocco.append(sotto)
            with contextlib.suppress(ValueError):  # un'ora impossibile nel nome del file
                if int(nome[1]) not in voti and (voto := _voto(blocco, nome[2])):  # il primo è il più nuovo
                    voti[int(nome[1])] = voto
    return Macchina(frozenset(trovati["CORRE"]), frozenset(trovati["CODA"] - trovati["CORRE"]), tuple(voti.items()))


def sul_mac(testo: str | None) -> list[str]:
    if testo is None:
        return ["Mac: non so"]
    righe = testo.splitlines()
    return [f"Mac: {frase}" for forma, frase in SUL_MAC if any(forma.match(riga) for riga in righe)]


# --- GitHub -------------------------------------------------------------------------------------------------------

def nome(pr: dict[str, Any]) -> str:
    """«O24, richiesta 1189 (a cosa serve)». Riservata, o senza un titolo che si legge: solo «un lavoro della casa»."""
    titolo = pr.get("title")
    if not isinstance(titolo, str) or not titolo.strip() or titoli_pubblici.riservato(titolo):
        return RISERVATO
    sessione = _SESSIONE.match(str((pr.get("head") or {}).get("ref")))
    scritto = _ORDINE.search(str(pr.get("body") or ""))
    chi = ""
    if sessione:
        chi = f"{scritto[1]}, " if scritto and scritto[2] == sessione[1] else f"sessione L{sessione[1]}, "
    scopo = " ".join(titolo.split()).removeprefix("Per: ")
    return f"{chi}richiesta {int(pr['number'])} ({scopo if len(scopo) <= 60 else scopo[:59].rstrip() + '…'})"


def _una_volta(esegui: Callable) -> Callable:
    """Lo stesso `gh api` chiesto due volte in un giro va a GitHub una volta sola."""
    gia: dict[tuple[str, ...], Any] = {}

    def chiedi(comando: list[str], **scelte: Any) -> Any:
        chiave = tuple(comando)
        if chiave not in gia:
            gia[chiave] = esegui(comando, **scelte)
        return gia[chiave]
    return chiedi


def _del_giro(chiesta: verde_per_unire.Richiesta, esegui: Callable) -> str:
    lettura = esito_giro.leggi(chiesta, esegui=esegui)
    if lettura.stato == esito_giro.ATTESA:
        return "giro in corso (GitHub)" if lettura.link else "aspetta il suo giro (GitHub)"
    return {esito_giro.VERDE: "giro verde (GitHub), aspetta di entrare", esito_giro.ROSSO: "giro rosso (GitHub)"}.get(lettura.stato, "giro: non so (GitHub)")


def _vale(voto: Voto, chiesta: verde_per_unire.Richiesta, esegui: Callable) -> bool:
    """Vero se il verdetto è di questo salvataggio. Una prova di gruppo ha un ramo suo: vale se è partita dopo l'arrivo."""
    if voto.ramo == chiesta.ramo:
        return voto.punta == chiesta.testa
    try:
        return voto.quando > esito_giro._arrivato(chiesta, esegui)
    except NonLetto:
        return False


def _della_prova(chiesta: verde_per_unire.Richiesta, vps: Macchina | None, esegui: Callable) -> str:
    if vps is None:
        return ""
    if chiesta.numero in vps.corre | vps.coda:
        return f", prova di unione {'in corso' if chiesta.numero in vps.corre else 'in fila'} (VPS)"
    voto = dict(vps.voti).get(chiesta.numero)
    if voto is None or not _vale(voto, chiesta, esegui):
        return ""
    return f", prova di unione {'verde' if voto.verde else 'rossa'} (VPS{', una metà' if voto.meta else ''})"


@dataclass
class Checklist:
    """Un giro: legge tutto e prepara le righe."""

    esegui: Callable
    vps: Macchina | None
    attese: dict[str, Any]  # numero della richiesta → [come sta, da quando]
    adesso: float

    def __post_init__(self) -> None:
        self.esegui = _una_volta(self.esegui)
        self.fatti: list[str] = []
        self.corso: list[str] = []
        self.dopo: list[str] = []

    def _fermo(self, numero: int, stato: str) -> str:
        """«, uguale da più di mezz'ora» se sta così da tanto. Un «non so» in mezzo non fa ripartire il conto."""
        if "non so" in stato:
            return ""
        prima = self.attese.get(str(numero))
        if not (isinstance(prima, list) and len(prima) == 2 and prima[0] == stato and isinstance(prima[1], (int, float))):
            self.attese[str(numero)] = [stato, self.adesso]
            return ""
        if "in corso (VPS)" in stato:  # una prova di unione dura anche un'ora: sta lavorando, non aspetta
            return ""
        return ", uguale da più di mezz'ora" if self.adesso - prima[1] > FERMO else ""

    def aperte(self) -> set[int]:
        richieste = giri_da_soli.aperte(self.esegui)
        schede = {pr["number"]: pr for pr in esito_giro._elenco(self.esegui, f"repos/{PRIVATO}/pulls?state=open&per_page=100")}
        for numero in sorted(richieste):
            try:
                chiesta = verde_per_unire.richiesta(numero, self.esegui)
                stato = _del_giro(chiesta, self.esegui) + _della_prova(chiesta, self.vps, self.esegui)
            except NonLetto:
                stato = "non so (GitHub)"
            self.corso.append(f"{nome(schede[numero])}: {stato}{self._fermo(numero, stato)}")
        for chiusa in set(self.attese) - {str(numero) for numero in richieste}:
            del self.attese[chiusa]
        return set(richieste)

    def _in_main(self, commit: object, promosso: str | None) -> str:
        if promosso is None:
            return "in sviluppo; in main non so"
        try:
            confronto = verde_per_unire._json(self.esegui, f"repos/{PRIVATO}/compare/{verde_per_unire._sha(commit, 'un lavoro entrato')}...{promosso}?per_page=1")
        except NonLetto:
            return "in sviluppo; in main non so"
        return "in main" if confronto.get("status") in ("ahead", "identical") else "in sviluppo, non ancora in main"

    def entrate(self) -> None:
        percorso = f"repos/{PRIVATO}/pulls?state=closed&base={BASE}&sort=updated&direction=desc&per_page=50"
        unite = sorted((pr for pr in esito_giro._elenco(self.esegui, percorso) if pr.get("merged_at")), key=lambda pr: (str(pr["merged_at"]), int(pr["number"])), reverse=True)
        promosso = None
        with contextlib.suppress(NonLetto):
            messaggio = str(esito_giro._dentro(verde_per_unire._json(self.esegui, f"repos/{PRIVATO}/commits/main"), "commit", "message"))
            promosso = trovato[1] if (trovato := _PROMOSSO.match(messaggio)) else None
        self.fatti += [f"{nome(pr)}: {self._in_main(pr.get('merge_commit_sha'), promosso)}" for pr in unite[:ENTRATI]]

    def prossimo(self) -> None:
        foglio = verde_per_unire._testo_base64(verde_per_unire._json(self.esegui, PORTINERIA), "la portineria").decode("utf-8", errors="replace")
        if (trovato := _PROSSIMO.search(foglio)) and not any(riga.startswith(f"{trovato[2]}, ") for riga in self.corso):
            self.dopo.append(f"{trovato[2]}, sessione {trovato[1]}")

    def testo(self, mac: list[str]) -> str:
        aperte: set[int] | None = None
        try:
            aperte = self.aperte()
            self.entrate()
            self.prossimo()
        except (NonLetto, KeyError, TypeError, ValueError):  # GitHub muto, o una risposta che non capisco
            self.corso.append("GitHub: non so")
        if self.vps is None:
            self.corso.append("VPS: non so")
        elif aperte is not None:
            self.corso += [f"{RISERVATO}: prova di unione in corso (VPS)" for _ in self.vps.corre - aperte]
        self.corso += mac
        posto = max(0, RIGHE - len(self.corso) - len(self.dopo))
        righe = [*(f"{FATTO} {riga}" for riga in self.fatti[:posto]), *(f"{CORSO} {riga}" for riga in self.corso), *(f"{DOPO} {riga}" for riga in self.dopo)]
        if len(righe) > RIGHE:
            righe = [*righe[:RIGHE - 1], f"{CORSO} e altri {len(righe) - RIGHE + 1}"]
        return "\n".join([*(righe or [f"{FATTO} nessun lavoro aperto"]), FINE])


# --- mandare ------------------------------------------------------------------------------------------------------

def su_telegram(testo: str) -> bool:
    """La strada di sempre. Vero solo se Telegram l'ha preso."""
    return notifica_mac.verso_telegram(["on run argv", testo, STRADA]) is True


def con_l_ora(testo: str, adesso: float) -> str:
    """Il messaggio intero. Con l'ora due checklist uguali a distanza di poco non sembrano un doppione allo script del Mac."""
    return f"{TITOLO}, ore {datetime.fromtimestamp(adesso, ROMA):%H:%M}\n{testo}"


def prepara(esegui: Callable, attese: dict[str, Any], adesso: float) -> str:
    """Guarda i computer e GitHub e scrive la checklist."""
    da_mac = sistema.nome() == "mac"
    vps = macchina(_uscita(DA_LONTANO if da_mac else DA_QUI, esegui))
    mac = sul_mac(_uscita(["ps", "-axo", "args="], esegui)) if da_mac else []
    with contextlib.ExitStack() as pila:
        try:  # sulla macchina Oracle le richieste si leggono con l'aiutante di O24
            chiedi = pila.enter_context(aiutante_richieste.collegato(esegui=esegui)) if giri_da_oracle.pronto() else esegui
        except giri_da_oracle.NonPronto:
            chiedi = esegui  # senza l'aiutante GitHub dirà di no, e la checklist dirà «non so»
        return Checklist(chiedi, vps, attese, adesso).testo(mac)


def main(argv: list[str] | None = None, registri: Path | None = None, esegui: Callable = subprocess.run, manda: Callable[[str], bool] = su_telegram) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], ["--mostra"]):
        print(__doc__, file=sys.stderr)
        return 2
    registro = (registri or sistema.cartella_registri()) / REGISTRO
    if argv:
        print(con_l_ora(prepara(esegui, dict(leggi_json(registro).get("attese") or {}), time.time()), time.time()))
        return 0
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(registro.with_suffix(".blocco"), "w", encoding="utf-8") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{ora} Un altro giro è già in corso.")
            return 0
        ricordo = leggi_json(registro)
        attese = dict(ricordo.get("attese") or {})
        testo = prepara(esegui, attese, time.time())
        nuova = testo != ricordo.get("mandata")
        partita = nuova and manda(con_l_ora(testo, time.time()))
        scrivi_json(registro, {"attese": attese, "mandata": testo if partita else ricordo.get("mandata")})
    print(f"{ora} " + ("Checklist mandata." if partita else "Telegram non l'ha presa: riprovo al prossimo giro." if nuova else "Niente di nuovo."))
    return 1 if nuova and not partita else 0


if __name__ == "__main__":
    sys.exit(main())
