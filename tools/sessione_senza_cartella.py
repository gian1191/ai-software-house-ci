"""Riconosce le sessioni morte perché la loro cartella di lavoro è sparita e dice se rifarle."""

from __future__ import annotations


def cartella_mancante(riga_fine: str) -> bool:
    return "FileNotFoundError" in (riga_fine or "") and "worktree" in (riga_fine or "")


def _interrotta(esito: str) -> bool:
    return "Interrotta" in esito or "FileNotFoundError" in esito


def da_rimettere_in_fila(nome: str, righe_stato: list[str], massimo: int = 2) -> bool:
    """Righe nel formato di fila-stato.txt: «nome: avviato DATA» e «nome: finito DATA ESITO»."""
    ultima = ""
    interrotti = 0
    for riga in righe_stato:
        if ":" not in riga:
            continue
        chi, resto = riga.split(":", 1)
        if chi.strip() != nome:
            continue
        resto = resto.strip()
        ultima = resto
        if resto.startswith("finito"):
            if "✅" in resto:
                return False
            if _interrotta(resto):
                interrotti += 1
    if not ultima.startswith("finito"):
        return False
    return _interrotta(ultima) and interrotti < massimo


def motivo(nome: str) -> str:
    return f"Ordine {nome}: la cartella di lavoro è sparita, lo rimetto in fila come nuovo tentativo (non è colpa del modello)."
