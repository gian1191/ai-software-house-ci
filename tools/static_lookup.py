"""Lookup sicuro di file statici tramite chiavi relative."""

from pathlib import Path


def trova_statico(cartella: Path, richiesto: str) -> Path | None:
    """
    Trova un file statico nella cartella usando una chiave relativa.

    Args:
        cartella: Directory radice dove cercare i file statici.
        richiesto: Chiave relativa del file (es. "sub/a.js").

    Returns:
        Path del file se trovato, None altrimenti.

    Note:
        Non usa resolve() né join sul parametro richiesto.
        Confronta solo le chiavi calcolate da rglob filtrato per file reali (non symlink).
    """
    if not cartella.is_dir():
        return None

    for p in cartella.rglob("*"):
        if not p.is_file():
            continue
        if p.is_symlink():
            continue
        try:
            chiave = p.relative_to(cartella).as_posix()
        except ValueError:
            continue
        if chiave == richiesto:
            return p
    return None
