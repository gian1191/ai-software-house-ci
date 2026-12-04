"""Dove mypy e ruff tengono la loro memoria (cache) quando la casa controlla il codice.

Prima ogni sessione riempiva la sua cartella di lavoro con un `.mypy_cache` da circa 200 MB e
mypy ripartiva da zero a ogni sessione: 15 GB di disco e molto lavoro sprecato per il Mac.
Ora la memoria sta in UN posto solo, fuori dalle cartelle di sessione, e si riusa.
"""
from __future__ import annotations

import os
from pathlib import Path

VARIABILE = "CASA_CACHE_CONTROLLI"


def cartella_cache(nome: str = "mypy") -> Path:
    """Cartella condivisa per la memoria dello strumento `nome`. Si può cambiare con CASA_CACHE_CONTROLLI."""
    base = os.environ.get(VARIABILE)
    radice = Path(base) if base else Path(__file__).resolve().parent.parent / "runs" / ".cache-controlli"
    return radice / nome
