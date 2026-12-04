"""Controllo sugli ordini: non più di MAX_FILE file diversi citati.

Misurato sulle sessioni di novembre 2026 (58 ordini con esito): con 6 o più file citati
nessun ordine è stato approvato (0 su 8); con meno di 6 ne passa circa uno su tre.
La lunghezza del testo, invece, non distingue gli ordini approvati dai bocciati: non si controlla.
"""
from __future__ import annotations

import re

MAX_FILE = 5
PERCORSO = re.compile(r"\b(?:tools|tests|templates|docs)/[\w./-]+\.\w+")


def file_citati(testo: str) -> list[str]:
    """Percorsi di file citati nell'ordine, senza doppioni, nell'ordine di comparsa."""
    return list(dict.fromkeys(PERCORSO.findall(testo)))


def messaggio(testo: str, massimo: int = MAX_FILE) -> str | None:
    """Frase di rifiuto se l'ordine cita troppi file, altrimenti None."""
    n = len(file_citati(testo))
    if n <= massimo:
        return None
    return (f"L'ordine cita {n} file diversi (massimo {massimo}): spezzalo in ordini più piccoli, "
            "uno per funzione con il suo test.")
