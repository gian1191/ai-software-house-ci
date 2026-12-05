"""Controllo sugli ordini: non più di MAX_FILE file diversi citati.

Misurato sulle sessioni di novembre 2026 (58 ordini con esito): con 6 o più file citati
nessun ordine è stato approvato (0 su 8); con meno di 6 ne passa circa uno su tre.
La lunghezza del testo, invece, non distingue gli ordini approvati dai bocciati: non si controlla.
I documenti in docs/ non contano: li chiede la casa stessa a ogni consegna, e contandoli rifiutava i suoi rifacimenti.
"""
from __future__ import annotations

import re

MAX_FILE = 5
PERCORSO = re.compile(r"\b(?:tools|tests|templates|docs)/[\w./-]+\.\w+")
TROPPI_FILE = "file diversi (massimo"


def file_citati(testo: str) -> list[str]:
    """Percorsi di file citati nell'ordine, senza doppioni, nell'ordine di comparsa."""
    return list(dict.fromkeys(PERCORSO.findall(testo)))


def messaggio(testo: str, massimo: int = MAX_FILE) -> str | None:
    """Frase di rifiuto se l'ordine cita troppi file, altrimenti None."""
    n = sum(1 for percorso in file_citati(testo) if not percorso.startswith("docs/"))
    if n <= massimo:
        return None
    return (f"L'ordine cita {n} file diversi (massimo {massimo}): spezzalo in ordini più piccoli, "
            "uno per funzione con il suo test.")


def riammesso(nome: str, testo: str, righe_stato: list[str]) -> bool:
    """Vero se l'ordine era stato saltato solo per «troppi file» e con la regola di adesso passa: torna in coda."""
    mie = [r for r in righe_stato if r.startswith(f"{nome}:")]
    return bool(mie) and ": SALTATO" in mie[-1] and TROPPI_FILE in mie[-1] and messaggio(testo) is None
