"""Quale sessione può partire adesso, e perché le altre no (ordine O36). Qui si legge e basta: chi apre è tools/apri_sessioni.py.

Il piano sta nel ramo dei dati `cervello`: `cervello/grafo.json` dice posto, pause, ordini e file di ogni sessione, e
`sessioni/<Lnn>.md` è il foglio con il modello e lo sforzo. Sono dati, mai comandi: da lì escono solo sigle, un modello e uno
sforzo di un elenco chiuso e nomi di file da confrontare. Un valore di forma diversa vuol dire «questa non parte». Il testo del
foglio arriva a Claude solo se Titolare l'ha approvato così com'è (`tools.apri_sessioni approva`).

Una sessione non parte se: è in pausa o non è il suo momento; è riservata (la apre Claude); il suo foglio manca; c'è già un suo
ramo, una sua richiesta (anche chiusa) o una sua copia di lavoro; tocca un file di un altro lavoro in corso. Se il piano non
dice quali file tocca, parte solo quando non c'è nessun altro lavoro in corso.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from tools import esito_giro, tetto_pr, verde_per_unire
from tools.verde_per_unire import PRIVATO, NonLetto

RAMO_DATI = "origin/cervello"
GRAFO = "cervello/grafo.json"
MODELLI = ("claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5")  # quelli scelti da Titolare
SFORZI = {"basso": "low", "medio": "medium", "alto": "high"}  # come li scrive il foglio → come li vuole Claude
FILE_PER_PAGINA, PAGINE = 100, 30  # GitHub non elenca più di 3000 file
_NOME = re.compile(r"L[0-9]{1,4}")
_ORDINE = re.compile(r"[A-Z]{1,2}[0-9]{1,3}[a-z]?")
_MODELLO = re.compile(r"^- \*\*Modello:\*\* [^`\n]*`([^`\n]+)`[^\n]*, sforzo (\w+)\.?\s*$", re.MULTILINE)
_DI_SESSIONE = re.compile(r"[lL]([0-9]{1,4})(?:-.*)?", re.DOTALL)


@dataclass(frozen=True)
class Lavoro:
    """Una sessione del piano che, per il piano, può partire."""

    nome: str
    posto: int
    ordini: tuple[str, ...]
    file: frozenset[str]
    riservata: bool = False

    @property
    def tema(self) -> str:
        """Il nome della sua copia di lavoro e, dopo «ai/», del suo ramo."""
        return "-".join([self.nome, *self.ordini]).lower()


@dataclass
class InCorso:
    """Quello che c'è già: su GitHub, nelle copie di lavoro e fra le sessioni aperte da qui."""

    viste: set[str] = field(default_factory=set)      # sessioni con un ramo, una richiesta o una copia
    richieste: dict[int, str] = field(default_factory=dict)  # richieste aperte che occupano un posto → ramo
    file: set[str] = field(default_factory=set)       # file toccati dai lavori in corso
    altri: bool = False                               # c'è almeno un lavoro in corso


def sessione_di(nome: str) -> str | None:
    """«ai/l492-o26» o «l492-o26» → «L492»; None se non è il nome di una sessione."""
    trovato = _DI_SESSIONE.fullmatch(nome.removeprefix("ai/"))
    return f"L{int(trovato[1])}" if trovato else None


# --- il piano -----------------------------------------------------------------------------------------------------

def _dal_ramo(casa: Path, percorso: str) -> str | None:
    """Un file del ramo dei dati; None se non c'è."""
    letto = verde_per_unire._git(casa, "show", f"{RAMO_DATI}:{percorso}")
    return letto.stdout if letto.returncode == 0 else None


def aggiorna_piano(casa: Path) -> None:
    verde_per_unire._git_riuscito(casa, "fetch", "--quiet", "--no-write-fetch-head", "origin",
                                  "+refs/heads/cervello:refs/remotes/origin/cervello")


def _lavori(grafo: dict) -> dict[str, Lavoro]:
    """Tutte le sessioni del piano. Quelle che non possono partire hanno posto 0."""
    ordini: dict[str, list[str]] = {}
    file: dict[str, set[str]] = {}
    for filo in grafo["fili"]:
        if filo["tipo"] == "esegue":
            ordini.setdefault(filo["da"], []).append(filo["a"].removeprefix("ordine:"))
        elif filo["tipo"] == "tocca":
            file.setdefault(filo["da"], set()).add(filo["a"].removeprefix("file:"))
    schede = {nodo["id"]: nodo for nodo in grafo["nodi"]}
    lavori = {}
    for chi, nodo in schede.items():
        nome = chi.removeprefix("sessione:")
        if nodo["tipo"] != "sessione" or not _NOME.fullmatch(nome):
            continue
        suoi = {sigla: schede.get(f"ordine:{sigla}", {}) for sigla in ordini.get(chi, []) if _ORDINE.fullmatch(sigla)}
        da_fare = tuple(sigla for sigla, scheda in suoi.items() if scheda.get("stato") == "da fare" and not scheda.get("in_pausa"))
        parte = nodo.get("puo_partire_adesso") is True and not nodo.get("in_pausa") and da_fare
        riservata = bool(nodo.get("riservata") or any(scheda.get("riservato") for scheda in suoi.values()))
        lavori[nome] = Lavoro(nome, int(nodo.get("posto") or 0) if parte else 0, da_fare, frozenset(file.get(chi, ())), riservata)
    return lavori


def piano(casa: Path) -> dict[str, Lavoro]:
    testo = _dal_ramo(casa, GRAFO)
    if testo is None:
        raise NonLetto("non trovo il piano nel ramo cervello")
    try:
        return _lavori(json.loads(testo))
    except (AttributeError, KeyError, TypeError, ValueError) as errore:
        raise NonLetto("il piano nel ramo cervello è scritto in un modo che non capisco") from errore


def foglio(casa: Path, nome: str) -> str | None:
    """Il testo del foglio di una sessione; None se manca."""
    return _dal_ramo(casa, f"sessioni/{nome}.md")


def impronta(testo: str) -> str:
    """Cambia se nel foglio cambia anche una lettera sola."""
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def modello_e_sforzo(testo: str | None) -> tuple[str, str] | None:
    """Dal foglio della sessione; None se il foglio manca o se dice qualcosa che non è nell'elenco."""
    righe = _MODELLO.findall(testo or "")
    if len(righe) != 1 or righe[0][0] not in MODELLI or righe[0][1] not in SFORZI:
        return None
    return righe[0][0], SFORZI[righe[0][1]]


# --- quello che c'è già -------------------------------------------------------------------------------------------

def _file_della_richiesta(numero: int, esegui: Callable) -> set[str]:
    trovati: set[str] = set()
    for pagina in range(1, PAGINE + 1):
        voci = esito_giro._elenco(esegui, f"repos/{PRIVATO}/pulls/{numero}/files?per_page={FILE_PER_PAGINA}&page={pagina}")
        trovati |= {str(voce[nome]) for voce in voci for nome in ("filename", "previous_filename") if voce.get(nome)}
        if len(voci) < FILE_PER_PAGINA:
            return trovati
    raise NonLetto(f"la richiesta {numero} cambia troppi file per confrontarli")


def in_corso(casa: Path, esegui: Callable = subprocess.run) -> InCorso:
    """Legge rami, richieste e copie di lavoro. Se una lettura non riesce: `NonLetto`, e chi chiama non apre niente."""
    quadro = InCorso()
    rami = verde_per_unire._git_riuscito(casa, "ls-remote", "origin", "refs/heads/ai/*")
    nomi = [riga.partition("\trefs/heads/")[2] for riga in rami.splitlines()]
    nomi += [cartella.name for cartella in (casa / "work").glob("[lL][0-9]*")]
    domanda = f"repos/{PRIVATO}/pulls?per_page=100&state="
    aperte = esito_giro._elenco(esegui, domanda + "open")
    try:
        for pr in [*aperte, *esito_giro._elenco(esegui, domanda + "all&sort=updated&direction=desc")]:
            nomi.append(str(pr["head"]["ref"]))
        quadro.richieste = {int(pr["number"]): str(pr["head"]["ref"]) for pr in aperte
                            if not tetto_pr.e_promozione(pr["head"]["ref"], pr["base"]["ref"])}
    except (KeyError, TypeError, ValueError) as errore:
        raise NonLetto("GitHub ha risposto sulle richieste in un modo che non capisco") from errore
    quadro.viste = {sessione for nome in nomi if (sessione := sessione_di(nome))}
    for numero in quadro.richieste:
        quadro.file |= _file_della_richiesta(numero, esegui)
    quadro.altri = bool(quadro.richieste)
    return quadro


# --- la scelta ----------------------------------------------------------------------------------------------------

def _stesso_file(suoi: Iterable[str], altri: set[str]) -> str | None:
    """Il primo file in comune. Il piano può nominare una cartella («docs/»): vale per tutto quello che c'è dentro."""
    for nome in sorted(suoi):
        if nome in altri or any(altro.startswith(nome.rstrip("/") + "/") for altro in altri):
            return nome
    return None


def perche_no(lavoro: Lavoro, quadro: InCorso) -> str | None:
    """Il motivo per cui questa sessione non parte adesso; None se si può."""
    if not lavoro.posto:
        return "nel piano non può partire adesso (finita, in pausa o aspetta altri lavori)"
    if lavoro.nome in quadro.viste:
        return "è già aperta, o lo è già stata: c'è un suo ramo, una sua richiesta o una sua copia"
    if lavoro.riservata:
        return "è riservata, la apre Claude"
    if comune := _stesso_file(lavoro.file, quadro.file):
        return f"tocca {comune}, che un altro lavoro sta cambiando"
    if not lavoro.file and quadro.altri:
        return "il piano non dice quali file tocca: parte solo quando non c'è nessun altro lavoro"
    return None


def candidate(lavori: dict[str, Lavoro], solo: str | None = None) -> list[Lavoro]:
    """In ordine di posto. Con `solo` una sessione sola, anche se non può partire: così si dice perché."""
    if solo is not None:
        return [lavori[solo]] if solo in lavori else []
    return sorted((lavoro for lavoro in lavori.values() if lavoro.posto > 0), key=lambda lavoro: lavoro.posto)
