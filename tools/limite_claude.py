"""Pausa della casa quando finisce il limite di Claude: rileva il messaggio, segna fino a quando, dice se la pausa è attiva."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

NOME_FILE = "PAUSA-CLAUDE.json"
ATTESA_BASE = timedelta(minutes=30)
FRASI = ("usage limit", "limit reached", "hit your limit", "rate limit")
ORA = re.compile(r"resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.IGNORECASE)


def rileva_limite(testo: str) -> bool:
    """Vero se il testo dell'errore del CLI dice che il limite di Claude è finito."""
    basso = (testo or "").lower()
    return any(frase in basso for frase in FRASI)


def fine_limite(testo: str, adesso: datetime) -> datetime:
    """Ora indicata nel testo («resets at 5pm», «resets 17:00»), prossima occorrenza; altrimenti adesso + 30 minuti."""
    trovato = ORA.search(testo or "")
    if not trovato:
        return adesso + ATTESA_BASE
    ora, minuti, suffisso = int(trovato.group(1)), int(trovato.group(2) or 0), (trovato.group(3) or "").lower()
    if suffisso == "pm" and ora < 12:
        ora += 12
    if suffisso == "am" and ora == 12:
        ora = 0
    if ora > 23 or minuti > 59:
        return adesso + ATTESA_BASE
    fine = adesso.replace(hour=ora, minute=minuti, second=0, microsecond=0)
    if fine <= adesso:
        fine += timedelta(days=1)
    return fine


def _file(cartella_runs: Path) -> Path:
    return Path(cartella_runs) / NOME_FILE


def segna_limite(cartella_runs: Path, testo: str, adesso: datetime) -> datetime:
    """Scrive la pausa e restituisce quando finisce."""
    fine = fine_limite(testo, adesso)
    Path(cartella_runs).mkdir(parents=True, exist_ok=True)
    _file(cartella_runs).write_text(
        json.dumps({"fino_a": fine.isoformat(), "motivo": (testo or "")[:200]}, ensure_ascii=False), encoding="utf-8")
    return fine


def pausa_attiva(cartella_runs: Path, adesso: datetime) -> tuple[bool, datetime | None]:
    """(True, fine) se la pausa c'è e non è scaduta; file mancante, rotto o scaduto -> (False, None)."""
    try:
        dati = json.loads(_file(cartella_runs).read_text(encoding="utf-8"))
        fine = datetime.fromisoformat(dati["fino_a"])
        if fine.tzinfo is not None and adesso.tzinfo is None:
            fine = fine.replace(tzinfo=None)
    except (OSError, ValueError, KeyError, TypeError):
        return False, None
    return (True, fine) if fine > adesso else (False, None)


def togli_pausa(cartella_runs: Path) -> None:
    _file(cartella_runs).unlink(missing_ok=True)
