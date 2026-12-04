"""Un ordine che cita come «già in main» dei file che in main non ci sono non deve partire."""
from __future__ import annotations

import re
from pathlib import Path

_FRASE_GIA_IN_MAIN = re.compile(r"già\s+(?:in|nel)\s+main", re.IGNORECASE)
_PAROLA = re.compile(r"[\w./-]+")
_ESTENSIONI = (".py", ".js", ".html", ".sh", ".json", ".txt", ".md")
_SEPARATORI = re.compile(r"[;\n]|\.\s")


def percorsi_dati_per_presenti(testo: str) -> list[str]:
    """Percorsi che l'ordine dichiara «già in main», senza doppioni, nell'ordine in cui compaiono.

    Si guarda a ogni frase (divisa da ; a capo o punto+spazio); le frasi con «già in main» contano.
    I blocchi dopo «FILE NUOVO:» sono file da creare, non da trovare.
    """
    prima_dei_file_nuovi = re.split(r"FILE NUOVO:", testo, maxsplit=1)[0]
    trovati: list[str] = []
    for frase in _SEPARATORI.split(prima_dei_file_nuovi):
        if not _FRASE_GIA_IN_MAIN.search(frase):
            continue
        for parola in _PAROLA.findall(frase):
            percorso = parola.rstrip(".")
            if "/" in percorso and percorso.endswith(_ESTENSIONI) and percorso not in trovati:
                trovati.append(percorso)
    return trovati


def file_mancanti(testo: str, radice: Path) -> list[str]:
    """Dei file dichiarati «già in main», quelli che non esistono sotto radice."""
    return [p for p in percorsi_dati_per_presenti(testo) if not (radice / p).is_file()]


_FILE_NUOVO = re.compile(r"FILE NUOVO:\s*(\S+)")


def file_nuovi(testo: str) -> list[str]:
    """Percorsi che l'ordine chiede di creare («FILE NUOVO: percorso»), senza doppioni."""
    trovati: list[str] = []
    for percorso in _FILE_NUOVO.findall(testo):
        if percorso not in trovati:
            trovati.append(percorso)
    return trovati


def gia_fatto(testo: str, radice: Path) -> bool:
    """True se l'ordine crea solo file che esistono già sotto radice: non c'è più niente da fare."""
    nuovi = file_nuovi(testo)
    return bool(nuovi) and all((radice / p).is_file() for p in nuovi)
