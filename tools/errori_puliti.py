"""Toglie dal messaggio d'errore le righe che non servono, così al modello arriva l'errore vero.

Esempio: mypy, per ogni file con funzioni senza tipi, scrive
`file.py:106: note: By default the bodies of untyped functions are not checked ... [annotation-unchecked]`.
Sono avvisi informativi, ma nel messaggio stavano in cima e coprivano gli errori (30 volte il 19/11).
"""
from __future__ import annotations

RUMORE = ("[annotation-unchecked]", "By default the bodies of untyped functions are not checked")


def senza_note_inutili(testo: str) -> str:
    """Il testo senza le note di mypy che non indicano nessun difetto."""
    return "\n".join(riga for riga in (testo or "").splitlines() if not any(r in riga for r in RUMORE))


def pulisci_report(report: dict) -> dict:
    """Copia del report dei controlli con `output` e `failures` ripuliti."""
    nuovo = dict(report)
    for chiave in ("output", "failures"):
        if isinstance(nuovo.get(chiave), str):
            nuovo[chiave] = senza_note_inutili(nuovo[chiave])
    return nuovo
