"""Avvisi dei controlli che c'erano già prima della sessione: bloccano solo se stanno nei file toccati."""

from __future__ import annotations


def riguardano_file(output: str, file_modificati: list[str]) -> bool:
    """Vero se almeno una riga dell'output inizia con uno dei percorsi modificati dalla sessione."""
    percorsi = [p for p in file_modificati if p]
    if not percorsi:
        return False
    for riga in (output or "").splitlines():
        riga = riga.strip()
        if any(riga.startswith(p) for p in percorsi):
            return True
    return False


def solo_file_toccati(output: str, file_modificati: list[str]) -> str:
    """Tiene solo le righe dei file modificati dalla sessione: gli avvisi sugli altri file non vanno al modello."""
    percorsi = [p for p in file_modificati if p]
    righe = [r for r in (output or "").splitlines() if any(r.strip().startswith(p) for p in percorsi)]
    return "\n".join(righe)
