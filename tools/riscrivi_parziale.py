"""Percorsi dei blocchi SEARCH/REPLACE falliti, per il ripiego «riscrivi il file intero»."""
from __future__ import annotations

import re

_PATTERNS = (
    re.compile(r"in (\S+) il blocco SEARCH non corrisponde"),
    re.compile(r"in (\S+) un blocco è chiuso male"),
    re.compile(r"in (\S+): il blocco SEARCH compare \d+ volte"),
    re.compile(r"^(\S+) non esiste", re.MULTILINE),
    re.compile(r"^(\S+) esiste già", re.MULTILINE),
)


def percorsi_falliti(errors: list[str]) -> list[str]:
    """Percorsi citati dai messaggi di workspace.apply_edits_partial, senza doppioni, in ordine."""
    trovati: list[str] = []
    for messaggio in errors:
        match = next((m for p in _PATTERNS if (m := p.search(messaggio))), None)
        if match and match.group(1) not in trovati:
            trovati.append(match.group(1))
    return trovati
