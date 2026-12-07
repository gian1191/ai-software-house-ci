"""Commit letti da git per la pagina /git dell'ufficio (sola lettura)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

TIMEOUT = 10
TITOLO_MAX = 120


def _voce(riga: str) -> dict | None:
    parti = riga.split('\t', 2)
    if len(parti) != 3 or not parti[0]:
        return None
    try:
        quando = int(parti[1])
    except ValueError:
        return None
    return {'sigla': parti[0], 'quando': quando, 'titolo': parti[2][:TITOLO_MAX]}


def commit(esegui: Callable, cartella: Path, argomenti: list[str]) -> list[dict]:
    """Commit di `git log <argomenti>`; elenco vuoto se git fallisce."""
    comando = ['git', 'log', *argomenti, '--format=%h%x09%ct%x09%s']
    try:
        risultato = esegui(comando, cwd=cartella, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return []
    if risultato.returncode != 0:
        return []
    voci = []
    for riga in risultato.stdout.splitlines():
        voce = _voce(riga)
        if voce is not None:
            voci.append(voce)
    return voci
