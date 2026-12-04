"""Controllo dei percorsi: un percorso ricevuto da fuori deve restare dentro la cartella permessa."""
from __future__ import annotations

import os
from pathlib import Path


def dentro(percorso: str | Path, base: str | Path | None = None) -> Path:
    """Il percorso risolto, se sta dentro `base` (di default la cartella corrente); altrimenti ValueError."""
    risolto = os.path.realpath(str(percorso))
    radice = os.path.realpath(str(base) if base is not None else os.getcwd())
    if risolto != radice and not risolto.startswith(radice + os.sep):
        raise ValueError(f"il percorso {str(percorso)!r} è fuori dalla cartella permessa")
    return Path(risolto)
