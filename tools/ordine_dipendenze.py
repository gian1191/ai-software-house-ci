"""Un ordine che cita come «già in main» dei file che sul ramo di lavoro non ci sono non deve partire."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tools import ramo_base

_FRASE_GIA_IN_MAIN = re.compile(r"già\s+(?:in|nel)\s+main", re.IGNORECASE)
_PAROLA = re.compile(r"[\w./-]+")
_ESTENSIONI = (".py", ".js", ".html", ".sh", ".json", ".txt", ".md", ".css", ".svg")
_SEPARATORI = re.compile(r"[;\n]|\.\s")
# La casa scrive i file da creare in più modi, con maiuscole o minuscole:
# «FILE NUOVO: x.py», «FILE NUOVO `x.py`, con questo contenuto», «file NUOVO x.py»,
# «file NUOVI x.py e y.css» (anche con virgole) e «nuovo file x.py».
_PERCORSO = r"[\w./-]+\.\w+"
_FILE_NUOVO = re.compile(
    rf"(?:FILE NUOVO(?::\s*`?|\s*`|\s+)|nuovo file\s+`?)(?P<uno>{_PERCORSO})"
    rf"|FILE NUOVI:?\s+(?P<elenco>(?:`?{_PERCORSO}`?(?:\s*,\s*|\s+e\s+)?)+)",
    re.IGNORECASE,
)
_UN_PERCORSO = re.compile(_PERCORSO)
# Solo la forma «FILE NUOVO:» maiuscola chiude la parte da leggere: le altre forme non tagliano la frase.
_INIZIO_FILE_NUOVI = re.compile(r"FILE NUOVO(?::\s*`?|\s*`)")


def ramo_di_lavoro(radice: Path, configurato: str | None = None) -> str | None:
    """Il ramo da cui la casa fa partire il lavoro: è lì che vanno cercati i file di un ordine."""
    return ramo_base.scelto(configurato, radice)


def presente(radice: Path, percorso: str, ramo: str | None = None) -> bool:
    """Vero se il percorso c'è sul ramo di lavoro (origin/<ramo>); senza quel ramo si guarda la cartella."""
    if ramo and _git(radice, "rev-parse", "--verify", "-q", f"origin/{ramo}"):
        return _git(radice, "cat-file", "-e", f"origin/{ramo}:{percorso}")
    return (radice / percorso).exists()


def _git(radice: Path, *argomenti: str) -> bool:
    return subprocess.run(["git", *argomenti], cwd=str(radice), capture_output=True, check=False).returncode == 0


def percorsi_dati_per_presenti(testo: str) -> list[str]:
    """Percorsi che l'ordine dichiara «già in main», senza doppioni, nell'ordine in cui compaiono.

    Si guarda a ogni frase (divisa da ; a capo o punto+spazio); le frasi con «già in main» contano.
    I blocchi dopo «FILE NUOVO:» sono file da creare, non da trovare.
    """
    prima_dei_file_nuovi = _INIZIO_FILE_NUOVI.split(testo, maxsplit=1)[0]
    trovati: list[str] = []
    for frase in _SEPARATORI.split(prima_dei_file_nuovi):
        if not _FRASE_GIA_IN_MAIN.search(frase):
            continue
        for parola in _PAROLA.findall(frase):
            percorso = parola.rstrip(".")
            if "/" in percorso and percorso.endswith(_ESTENSIONI) and percorso not in trovati:
                trovati.append(percorso)
    return trovati


def file_mancanti(testo: str, radice: Path, ramo: str | None = None) -> list[str]:
    """Dei file dichiarati «già in main», quelli che non esistono sul ramo di lavoro."""
    return [p for p in percorsi_dati_per_presenti(testo) if not presente(radice, p, ramo)]


def file_nuovi(testo: str) -> list[str]:
    """Percorsi che l'ordine chiede di creare («FILE NUOVO»), senza doppioni."""
    trovati: list[str] = []
    for trovato in _FILE_NUOVO.finditer(testo):
        if trovato.group("uno"):
            percorsi = [trovato.group("uno")]
        else:
            percorsi = _UN_PERCORSO.findall(trovato.group("elenco"))
        for percorso in percorsi:
            if percorso not in trovati:
                trovati.append(percorso)
    return trovati


def gia_fatto(testo: str, radice: Path, ramo: str | None = None) -> bool:
    """True se l'ordine crea solo file che esistono già sul ramo di lavoro: non c'è più niente da fare."""
    nuovi = file_nuovi(testo)
    return bool(nuovi) and all(presente(radice, p, ramo) for p in nuovi)
