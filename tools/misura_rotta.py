"""Il campanello della misura: quando la bilancia delle righe nuove non riesce a pesare, lo dice (ordine S22).

La misura (tools/sonar_copertura.py) fa girare le prove chiuse nel recinto. Se una prova cade, se il recinto o coverage
mancano, se il rapporto non arriva, non c'è nessun peso: non è «righe scoperte», è la bilancia ferma. Qui si legge
l'uscita di unittest (quali fogli sono caduti, il primo errore, quali prove si sono saltate con il segno di
tests/nel_recinto.py) e si avvisa Titolare una volta sola per la stessa causa, per la strada di tools/notifica_esito.py.
Lo usa anche la sentinella di ogni giorno (tools/sentinella_recinto.py).
"""
from __future__ import annotations

import re
from pathlib import Path

from tools import notifica_esito, telegram_testi

TITOLO = "LA MISURA NON RIESCE A PESARE"
SERVE_FUORI = "serve fuori dal recinto"  # la stessa frase di tests/nel_recinto.py: il motivo delle prove saltate
CASA = Path(__file__).resolve().parent.parent
REGISTRO = "avvisi-misura.json"  # in runs/ della casa: le cause già dette, con l'ultima volta che si sono viste
DILLO = "dillo a Claude nella chat del progetto, così la ripara"
MASSIMO = 200
_CADUTA = re.compile(r"^(?:FAIL|ERROR): .*?\btests\.(\w+)")
_PROVA = re.compile(r"^(?:FAIL|ERROR): .*?\b(tests\.[\w.]+)", re.MULTILINE)
_SALTATA = re.compile(r"\(tests\.(\w+)\.([\w.]+)\)(?: \([^\n]*\))?(?:\n[^\n]*)? \.\.\. skipped ['\"]" + re.escape(SERVE_FUORI))
_ERRORE = re.compile(r"[A-Za-z_][\w.]*(?:: .*)?")
# Percorsi, insiemi (Python li scrive ogni volta in un altro ordine), nomi provvisori, numeri e sigle dei salvataggi.
_CAMBIA_OGNI_VOLTA = re.compile(r"\{[^{}]*\}|(?:/[^\s/'\"]+){2,}|\btmp\w+|\b[0-9a-f]{7,}\b|-(?=[a-z_]*\d)\w+|\d+", re.IGNORECASE)
# Dove sta un oggetto in memoria (`<Foo object at 0x7f3a…>`): si toglie per primo, o le sue lettere restano (S22b).
_INDIRIZZO = re.compile(r"\b0x[0-9a-f]{6,}\b", re.IGNORECASE)
_RESOCONTO = re.compile(r"^(?:FAIL|ERROR): ", re.MULTILINE)


def fogli_caduti(uscita: str) -> list[str]:
    """I fogli di prova che hanno almeno una prova rossa, dall'uscita di unittest."""
    trovati = (_CADUTA.match(riga) for riga in uscita.splitlines())
    return sorted({f"tests/{trovato[1]}.py" for trovato in trovati if trovato})


def prima_prova(uscita: str) -> str:
    """Il nome intero della prima prova rossa («tests.test_x.Classe.test_a»), o niente."""
    trovata = _PROVA.search(uscita)
    return trovata[1] if trovata else ""


def primo_errore(uscita: str) -> str:
    """La prima riga dell'errore («PermissionError: …»); senza un errore di Python, l'ultima riga scritta.

    Si guarda dal resoconto in poi: prima, una prova verde può scrivere un errore per finta."""
    dentro = False
    resoconto = _RESOCONTO.search(uscita)
    uscita = uscita[resoconto.start():] if resoconto else uscita
    for riga in uscita.splitlines():
        if riga.startswith("Traceback (most recent call last)"):
            dentro = True
        elif dentro and _ERRORE.fullmatch(riga):
            return riga[:MASSIMO]
    righe = [riga.strip() for riga in uscita.splitlines() if riga.strip()]
    return righe[-1][:MASSIMO] if righe else "nessuna spiegazione"


def prove_saltate(uscita: str) -> dict[str, list[str]]:
    """Le prove saltate con il segno, per modulo: «tests.test_x» -> i loro nomi (serve l'uscita di `unittest -v`)."""
    saltate: dict[str, list[str]] = {}
    for modulo, nome in _SALTATA.findall(uscita):
        saltate.setdefault(f"tests.{modulo}", []).append(nome)
    return saltate


def messaggio(fogli: list[str], errore: str) -> str:
    """La frase per chi lavora: il titolo suo, i fogli caduti (se ce ne sono) e la prima riga dell'errore."""
    caduti = f"fogli di prova caduti: {', '.join(fogli)}. " if fogli else ""
    return f"{TITOLO}: {caduti}Errore: {errore}"


def causa(errore: str, prova: str = "") -> str:
    """Cosa fa dire «è sempre la stessa»: l'errore senza quello che cambia a ogni giro (numeri, percorsi, sigle,
    indirizzi di memoria).

    Un confronto fallito (AssertionError) scrive i due valori, che possono cambiare sempre, e si somiglia in prove che
    non c'entrano fra loro: lì conta il nome della prova."""
    if prova and errore.startswith("AssertionError"):
        return f"{prova} AssertionError"
    return _CAMBIA_OGNI_VOLTA.sub("…", _INDIRIZZO.sub("…", errore))


def _casa() -> Path:
    """La cartella della casa, anche quando la misura parte da una copia di lavoro (work/<tema>)."""
    return CASA.parent.parent if CASA.parent.name == "work" else CASA


def _semplice(errore: str) -> str:
    """L'errore viene da una prova: nell'avviso entrano solo lettere, numeri e segni innocui, su una riga corta."""
    pulito = " ".join(re.sub(r"[^\w .,:;/()-]", " ", errore).replace(" with title", " ").split())
    return telegram_testi._corta(pulito)


def avvisa(fogli: list[str], errore: str, fare: str = telegram_testi.CLAUDE, registro: Path | None = None,
           prova: str = "") -> bool:
    """Un avviso a Titolare, una volta sola per la stessa causa. Vero se è partito adesso. Non solleva mai.

    `prova`: il nome della prima prova rossa (`prima_prova`), che distingue due confronti falliti."""
    altri = f" e altri {len(fogli) - 1}" if len(fogli) > 1 else ""
    cosa = f"nella stanza chiusa cade la prova {Path(fogli[0]).stem}{altri}" if fogli else "manca un pezzo per misurare"
    titolo, testo = telegram_testi.tre_righe(
        "NON riuscito: pesare quante righe nuove sono provate", f"Perché: {cosa} ({_semplice(errore)})", fare)
    return notifica_esito.manda_una_volta(causa(errore, prova), titolo, testo, registro or _casa() / "runs" / REGISTRO)
