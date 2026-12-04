"""Una sessione della casa è viva se ha scritto eventi da poco.

Le sessioni nuove partono con `start_house.py --task "..."`: il loro nome non compare in `ps`,
quindi cercarlo lì le fa credere morte (la pulizia ha tolto la cartella di lavoro a una sessione
che stava ancora facendo la prova di partenza). Qui si guarda il file `runs/<sessione>/events.jsonl`.
"""
from __future__ import annotations

import time
from pathlib import Path

MINUTI = 30  # la prova di partenza dura circa 9 minuti senza scrivere eventi
RUNS = Path(__file__).resolve().parent.parent / "runs"


def eventi_recenti(nome: str, runs: Path | None = None, minuti: int = MINUTI, adesso: float | None = None) -> bool:
    """Vero se runs/<nome>/events.jsonl è stato scritto negli ultimi `minuti` minuti."""
    if not nome or "/" in nome:
        return False
    try:
        modificato = ((runs or RUNS) / nome / "events.jsonl").stat().st_mtime
    except OSError:
        return False
    return ((adesso if adesso is not None else time.time()) - modificato) < minuti * 60
