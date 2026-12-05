"""L'interruttore della copia pubblica visto da una cartella della casa, anche da un suo worktree."""
from __future__ import annotations

from pathlib import Path

from tools import controlli_pubblici, promozione_pubblica


def accesa(cartella: Path | str) -> bool:
    radice = Path(cartella).resolve()
    if radice.parent.name == "work":
        radice = radice.parent.parent
    return controlli_pubblici.attivi(radice)


def progetto_sonar(cartella: Path | str, privato: str) -> str:
    """Il progetto Sonar da leggere: quello della copia se è accesa, perché il privato è fermo."""
    return promozione_pubblica.PROGETTO if accesa(cartella) else privato


def file_del_valore(cartella: Path | str, file: Path) -> Path:
    """I numeri «buoni» della copia stanno a parte: non si confrontano con quelli del privato."""
    return file.with_name(f"{file.stem}-copia{file.suffix}") if accesa(cartella) else file
