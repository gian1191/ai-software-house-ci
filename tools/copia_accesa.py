"""L'interruttore della copia pubblica visto da una cartella della casa, anche da un suo worktree."""
from __future__ import annotations

from pathlib import Path

from tools import controlli_pubblici


def accesa(cartella: Path | str) -> bool:
    radice = Path(cartella).resolve()
    if radice.parent.name == "work":
        radice = radice.parent.parent
    return controlli_pubblici.attivi(radice)
