"""PR della casa il cui lavoro è già in fila come ordine «rilavora-pr-N»: si chiudono, il lavoro lo rifà la casa.

Una PR rifiutata che ha il suo ordine di rifacimento in fila (riga attiva, riga rimessa a posto con «#»,
o ordini spezzati «rilavora-pr-N-spezzato/») non serve più aperta: contava tra le PR aperte e frenava la casa.
Senza un ordine in fila la PR non si tocca (la decide Gianluca).
"""

from __future__ import annotations

import re
from pathlib import Path


def numeri_in_carico(fila_testo: str) -> set[int]:
    """Numeri delle PR che hanno in fila un ordine di rifacimento (anche sostituito da ordini più piccoli)."""
    trovati = set()
    for riga in fila_testo.splitlines():
        for numero in re.findall(r"rilavora-pr-(\d+)", riga):
            trovati.add(int(numero))
    return trovati


def motivi(fila_testo: str) -> dict[int, str]:
    """numero della PR -> frase per il commento di chiusura."""
    return {n: f"il lavoro lo rifà la casa con l'ordine rilavora-pr-{n} in fila" for n in numeri_in_carico(fila_testo)}


def con_ordine(trovati: dict[int, str], cartella: Path) -> dict[int, str]:
    """Solo le PR il cui ordine di rifacimento è scritto davvero: chiudendole non si perde la richiesta."""
    return {n: frase for n, frase in trovati.items()
            if (cartella / f"rilavora-pr-{n}.txt").is_file() or (cartella / f"rilavora-pr-{n}-spezzato").is_dir()}
