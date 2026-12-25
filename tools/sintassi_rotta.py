"""File con errore di sintassi per più cicli di fila: si rimette com'era in main (o si toglie se è nuovo).

Caso 155758: `svuota_cestino.py` è rimasto «unexpected indent» per 4 cicli. Ogni patch SEARCH/REPLACE
sul file rotto lo peggiorava; riscrivere da zero è più sicuro che rattoppare.
"""
from __future__ import annotations

import re
from pathlib import Path

from tools import workspace

_SINTASSI = re.compile(r"^(\S+\.py):\d+: errore di sintassi", re.MULTILINE)


def file_rotti(feedback: str) -> set[str]:
    """Percorsi .py che il feedback dei controlli segnala con un errore di sintassi."""
    return set(_SINTASSI.findall(feedback or ""))


def a_liste(storico: list[set[str]]) -> list[list[str]]:
    """Lo storico come liste ordinate: si può salvare nello stato del grafo (checkpoint)."""
    return [sorted(insieme) for insieme in storico]


def da_liste(storico) -> list[set[str]]:
    """Il contrario di a_liste: dallo stato si torna agli insiemi."""
    return [set(elemento) for elemento in storico or []]


def ripetuti(storico: list[set[str]], minimo: int = 2) -> list[str]:
    """File rotti in TUTTI gli ultimi `minimo` cicli, in ordine alfabetico."""
    if len(storico) < minimo:
        return []
    comuni = set.intersection(*storico[-minimo:])
    return sorted(comuni)


def azzera(worktree: Path, percorsi: list[str], base: str = "origin/main") -> list[str]:
    """Rimette da `base` i file che vi esistono, toglie quelli nuovi. Restituisce i percorsi sistemati.

    Se git non sa dire se un file c'era, il file resta com'è: il silenzio non vuol dire «è nuovo»."""
    fatti: list[str] = []
    radice = Path(worktree).resolve()
    for percorso in percorsi:
        destinazione = (radice / percorso).resolve()
        if not destinazione.is_relative_to(radice):
            continue  # percorso fuori dalla cartella di lavoro: mai toccarlo
        in_base = workspace.lancia_git(radice, "ls-tree", "--name-only", base, "--", percorso)
        if in_base.returncode != 0:
            continue
        if in_base.stdout.strip():
            if workspace.lancia_git(radice, "checkout", base, "--", percorso).returncode == 0:
                fatti.append(percorso)
        elif destinazione.is_file():
            destinazione.unlink()
            fatti.append(percorso)
    return fatti


def istruzione(percorsi: list[str]) -> str:
    """Testo per il Developer: il file rotto è stato rimesso a posto, va riscritto per intero."""
    elenco = ", ".join(percorsi)
    return (f"Il file {elenco} aveva errori di sintassi da più cicli: l'ho rimesso com'era in main (o tolto se era nuovo). "
            "Riscrivilo PER INTERO in un solo blocco `FILE: percorso` con SEARCH vuoto e tutto il codice nel REPLACE, "
            "rispettando i rientri a 4 spazi; non usare blocchi SEARCH su questo file.")
