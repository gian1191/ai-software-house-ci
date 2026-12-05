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


MASSIMO_FALLITI = 3  # tentativi di spezzatura andati male per lo stesso ordine in un giorno


def _file_falliti(cartella: Path, giorno: datetime.date) -> Path:
    return cartella / f"falliti-{giorno.isoformat()}.txt"


def falliti(cartella: Path, nome: str, giorno: datetime.date | None = None) -> int:
    """Quante volte oggi la spezzatura di questo ordine è andata male."""
    try:
        righe = _file_falliti(cartella, giorno or datetime.date.today()).read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    return righe.count(nome)


def registra_fallito(cartella: Path, nome: str, giorno: datetime.date | None = None) -> None:
    cartella.mkdir(parents=True, exist_ok=True)
    with _file_falliti(cartella, giorno or datetime.date.today()).open("a", encoding="utf-8") as uscita:
        uscita.write(nome + "\n")
