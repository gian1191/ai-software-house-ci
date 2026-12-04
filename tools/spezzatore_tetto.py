"""Tetto giornaliero dello spezzatore: quante spezzature si possono ancora fare oggi."""

from __future__ import annotations

import datetime
from pathlib import Path

TETTO = 6


def _file(cartella: Path, giorno: datetime.date) -> Path:
    return cartella / f"conteggio-{giorno.isoformat()}.txt"


def fatte(cartella: Path, giorno: datetime.date | None = None) -> int:
    """Spezzature già fatte nel giorno (0 se il file non c'è o è rotto)."""
    percorso = _file(cartella, giorno or datetime.date.today())
    try:
        return max(0, int(percorso.read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        return 0


def rimaste(cartella: Path, giorno: datetime.date | None = None) -> int:
    return max(0, TETTO - fatte(cartella, giorno))


def registra(cartella: Path, quante: int = 1, giorno: datetime.date | None = None) -> int:
    """Aggiunge `quante` spezzature al conteggio del giorno e dà il totale."""
    giorno = giorno or datetime.date.today()
    cartella.mkdir(parents=True, exist_ok=True)
    totale = fatte(cartella, giorno) + max(0, quante)
    _file(cartella, giorno).write_text(str(totale), encoding="utf-8")
    return totale
