"""Dopo due firme SEARCH di fila, gli ordini che modificano file esistenti vanno allo spezzatore."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from tools import firma_errore, firma_nota

PERCORSO = re.compile(r"\b(?:tools|tests|templates|docs)/[\w./-]+\.\w+")
NUOVO = re.compile(r"FILE NUOVO:\s*(\S+)")
MODIFICA = re.compile(r"\b(?:modifica|aggiungi in|sostituisci)\b|^FILE:", re.IGNORECASE)


def file_esistenti_modificati(testo: str, radice: Path) -> list[str]:
    """File già presenti citati in righe che chiedono di modificarli."""
    nuovi = set(NUOVO.findall(testo))
    trovati: list[str] = []
    for riga in testo.splitlines():
        if not MODIFICA.search(riga.strip()):
            continue
        for percorso in PERCORSO.findall(riga):
            if percorso not in nuovi and percorso not in trovati and (radice / percorso).is_file():
                trovati.append(percorso)
    return trovati


def motivo_blocco(testo: str, righe_stato: Iterable[str], radice: Path) -> str:
    """Motivo per non far partire l'ordine, oppure stringa vuota."""
    if not firma_errore.serie_da_fermare(firma_nota.firme_ultimi_ordini(righe_stato)):
        return ""
    modificati = file_esistenti_modificati(testo, radice)
    if not modificati:
        return ""
    return (f"{firma_nota.NOTA}: gli ultimi due ordini sono finiti con errori SEARCH e questo "
            f"modifica {', '.join(modificati)}: va allo spezzatore")
