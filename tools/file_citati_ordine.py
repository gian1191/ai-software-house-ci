"""File citati per nome nell'ordine: entrano sempre nel contesto, anche fuori dall'elenco corto.

L'elenco dei file che il Ricercatore (Context_Builder) mostra al modello si ferma ai primi
400 file in ordine alfabetico. In un repo più grande (es. `tools/load_guard.py`) i file
in fondo non comparivano, la scelta del modello veniva scartata e lo sviluppatore scriveva
i test alla cieca. Qui si leggono i percorsi scritti nell'ordine e si tengono quelli che
esistono davvero tra i file versionati.
"""
from __future__ import annotations

import re

PERCORSO_RE = re.compile(r"(?<![\w/.-])((?:[\w-]{1,60}/){0,8}[\w-]{1,60}\.[A-Za-z0-9]{1,6})(?![\w/-])")


def citati(task: str, tutti: set[str], limite: int = 5) -> list[str]:
    """Percorsi presenti nel testo che sono file versionati (`tutti`), nell'ordine di comparsa."""
    trovati = [m.group(1) for m in PERCORSO_RE.finditer(task or "")]
    return [p for p in dict.fromkeys(trovati) if p in tutti][:limite]


def unisci(citati_: list[str], scelti: list[str], massimo: int) -> list[str]:
    """Prima i file citati, poi quelli scelti dal modello; i citati non si tagliano mai."""
    return list(dict.fromkeys([*citati_, *scelti]))[:max(massimo, len(citati_))]
