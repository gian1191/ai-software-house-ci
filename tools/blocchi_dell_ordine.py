"""Se l'ordine contiene già i blocchi pronti (SEARCH/REPLACE e file nuovi), li applica la casa, senza il modello.

Caso retest 22/11: un ordine con tre SEARCH esatti è stato ignorato dal modello, che ha riscritto tutto
il file e ha fatto 13 cicli. Qui i blocchi si provano a secco sul codice vero: se tutti si applicano e
coprono tutti i file citati con «FILE:» o «FILE NUOVO:», la risposta del Developer è quella dell'ordine.
Se anche uno solo non va, si torna al modello come prima.
"""
from __future__ import annotations

import re
from pathlib import Path

from tools import workspace

INTESTAZIONE = re.compile(r"^FILE(?: NUOVO)?:\s*`?([^\s`]+)`?\s*$", re.M)
FILE_NUOVO = re.compile(r"^FILE NUOVO:\s*`?(?P<path>[^\s`]+)`?\s*\n<<<FILE\n(?P<testo>.*?)^FILE>>>", re.S | re.M)


def _file_nuovi_come_blocchi(task: str) -> str:
    """I file nuovi scritti «<<<FILE … FILE>>>» diventano blocchi a SEARCH vuoto."""
    return "\n".join(f"FILE: {m['path']}\n<<<<<<< SEARCH\n=======\n{m['testo']}>>>>>>> REPLACE\n"
                     for m in FILE_NUOVO.finditer(task))


def risposta_dall_ordine(task: str, worktree: Path, protected: list[str] | None = None) -> str | None:
    """Il testo dei blocchi dell'ordine se si applicano tutti e coprono ogni file citato, altrimenti None."""
    if "<<<<<<< SEARCH" not in task and "<<<FILE" not in task:
        return None
    nuovi = _file_nuovi_come_blocchi(task)
    senza_nuovi = FILE_NUOVO.sub("", task)
    rejected: list[str] = []
    edits = workspace.parse_edits(senza_nuovi, rejected)
    edits += workspace.parse_edits(nuovi, rejected) if nuovi else []
    if rejected or not edits:
        return None
    citati = {workspace.normalize_path(p, worktree) for p in INTESTAZIONE.findall(task)}
    coperti = {workspace.normalize_path(e.path, worktree) for e in edits}
    if not citati <= coperti:
        return None
    pending = workspace._Pending()  # noqa: SLF001
    try:
        for e in edits:
            workspace._apply_one(worktree, e, protected or [], pending)  # noqa: SLF001
    except (ValueError, OSError, workspace.WorkspaceError):
        return None
    return "\n".join(
        f"FILE: {e.path}\n<<<<<<< SEARCH\n{e.search}=======\n{e.replace}>>>>>>> REPLACE\n" for e in edits)
