"""Prima di cominciare: i file che l'ordine dice «esistono già» ci sono davvero nella versione di partenza?"""

from __future__ import annotations

import re
from pathlib import Path

INIZIO = re.compile(r"esist\w+\s+già|già\s+presenti?|già\s+c'è", re.IGNORECASE)
SEPARATORE = re.compile(r"\.\s|\n")
PERCORSO = re.compile(r"(?:tools|tests|templates|docs|skills)/[\w./-]*\w\.\w+")


def percorsi_dati_per_esistenti(testo_ordine: str) -> list[str]:
    """Percorsi scritti nella stessa frase di «esiste già» o «già presente», senza doppioni, in ordine."""
    trovati: list[str] = []
    for frase in SEPARATORE.split(testo_ordine or ""):
        if not INIZIO.search(frase):
            continue
        for percorso in PERCORSO.findall(frase):
            if percorso not in trovati:
                trovati.append(percorso)
    return trovati


def file_mancanti(testo_ordine: str, radice) -> list[str]:
    """Dei percorsi dati per esistenti, quelli che sotto la radice non ci sono."""
    return [p for p in percorsi_dati_per_esistenti(testo_ordine) if not (Path(radice) / p).is_file()]


def messaggio(mancanti: list[str]) -> str:
    """Frase in italiano semplice per chi lancia l'ordine; vuota se non manca niente."""
    if not mancanti:
        return ""
    return ("Prima di cominciare: l'ordine dice che questi file esistono già, ma nella versione di partenza non ci sono: "
            + ", ".join(mancanti) + ". Unisci prima il lavoro che li crea, poi rilancia l'ordine.")
