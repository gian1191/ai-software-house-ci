"""Correzione automatica degli errori mypy puramente meccanici, senza chiedere nulla al modello.

Oggi: «Incompatible default for parameter "x" (default has type "None", ...)», cioè un parametro
scritto `x: T = None`, che diventa `x: T | None = None`.
"""
from __future__ import annotations

import re
from pathlib import Path

DEFAULT_NONE = re.compile(
    r'^(?P<file>[\w./-]{1,200}\.py):(?P<riga>\d{1,6}): error: Incompatible default for (?:parameter|argument) '
    r'"(?P<nome>\w{1,100})" \(default has type "None"')


def correggi_riga(riga: str, nome: str) -> str | None:
    """`nome: T = None` → `nome: T | None = None` nella riga; None se non si riconosce o è già a posto."""
    trovato = re.search(rf"\b{re.escape(nome)}\s*:\s*(?P<tipo>.+?)\s*=\s*None\b", riga)
    if not trovato:
        return None
    tipo = trovato.group("tipo")
    if re.search(r"\bNone\b|\bOptional\b", tipo):
        return None
    return riga[:trovato.start("tipo")] + f"{tipo} | None" + riga[trovato.end("tipo"):]


def correggi(output_mypy: str, radice: Path) -> list[str]:
    """Applica le correzioni ai file di `radice`; ritorna le descrizioni di ciò che ha cambiato."""
    radice = Path(radice).resolve()
    fatte: list[str] = []
    for riga_errore in output_mypy.splitlines():
        m = DEFAULT_NONE.match(riga_errore.strip())
        if not m:
            continue
        percorso = (radice / m["file"]).resolve()
        if radice not in percorso.parents or not percorso.is_file():
            continue
        righe = percorso.read_text(encoding="utf-8").split("\n")
        indice = int(m["riga"]) - 1
        if not 0 <= indice < len(righe):
            continue
        nuova = correggi_riga(righe[indice], m["nome"])
        if nuova is None:
            continue
        righe[indice] = nuova
        percorso.write_text("\n".join(righe), encoding="utf-8")
        fatte.append(f'{m["file"]}:{m["riga"]} «{m["nome"]}» ora ammette None')
    return fatte
