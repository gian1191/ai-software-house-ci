"""Funzioni citate per nome nell'ordine: entrano sempre nel contesto del Developer.

Se l'ordine dice «dentro passi_pr» e `def passi_pr` sta in un file già scelto, la parola
diventa una parola chiave in più: il codice di quella funzione si mostra intero (e passa
avanti agli altri pezzi quando il budget è stretto).
"""
from __future__ import annotations

import re
from pathlib import Path

PAROLA_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")


def nomi_citati(task: str, worktree: Path, files: list[str]) -> list[str]:
    """Nomi presenti nel testo dell'ordine che esistono come `def nome` nei file letti (ordine di comparsa)."""
    candidati = list(dict.fromkeys(PAROLA_RE.findall(task or "")))
    if not candidati:
        return []
    testi = []
    for percorso in files:
        if not percorso.endswith(".py"):
            continue
        try:
            testi.append((worktree / percorso).read_text())
        except (OSError, UnicodeDecodeError):
            continue
    definiti: set[str] = set()
    for testo in testi:
        definiti.update(re.findall(r"^\s*(?:async\s+)?def\s+(\w+)", testo, re.M))
    return [n for n in candidati if n in definiti]


def con_nomi_citati(keywords: list[str], task: str, worktree: Path, files: list[str]) -> list[str]:
    """Le parole chiave della selezione più i nomi citati dall'ordine, senza doppioni."""
    return list(dict.fromkeys([*nomi_citati(task, worktree, files), *keywords]))


def errore_vero(errors: list[str]) -> str:
    """Perché un ciclo non cambia nessun file: l'errore vero degli altri blocchi, se c'è."""
    if errors:
        return "nessuna modifica applicata:\n" + "\n\n".join(errors)
    return "le modifiche non cambiano nessun file"
