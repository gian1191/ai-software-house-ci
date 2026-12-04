"""Dice se un ordine chiede di creare file che esistono già: in quel caso non va rilanciato.

Non chiama git né la rete: chi lo usa passa `esiste`, una funzione percorso -> bool.
"""
from __future__ import annotations

import re
from typing import Callable

_FILE = re.compile(r"\b((?:tools|tests)/[\w./-]+\.py)\b")
_CREA = re.compile(r"\bcrea\b(?:(?!\.(?:\s|$))[^\n])*", re.IGNORECASE)


def file_citati(testo: str) -> list[str]:
    """Percorsi tools/*.py e tests/*.py nominati dopo «crea» o «crea SOLO», senza doppioni."""
    trovati: list[str] = []
    for frase in _CREA.findall(testo):
        for percorso in _FILE.findall(frase):
            if percorso not in trovati:
                trovati.append(percorso)
    return trovati


def gia_fatto(testo: str, esiste: Callable[[str], bool]) -> bool:
    """Vero se l'ordine cita file da creare e sono tutti già presenti."""
    citati = file_citati(testo)
    return bool(citati) and all(esiste(p) for p in citati)
