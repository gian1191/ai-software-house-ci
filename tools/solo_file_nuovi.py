"""Ordini «crea SOLO questi file. Non modificare altri file»: i blocchi su altri file si scartano subito.

Casi 152828 e 155758: il modello tentava SEARCH/REPLACE su file esistenti (sessioni_superate.py,
pulizia_automatica.py) che l'ordine vietava; ogni tentativo bruciava un ciclo.
"""
from __future__ import annotations

import re

from tools import ordine_gia_fatto

_CREA_SOLO = re.compile(r"\bcrea\s+SOLO\b", re.IGNORECASE)
_NUOVO = re.compile(r"(?:NUOVO\s+FILE|FILE\s+NUOVO)\s*:\s*((?:tools|tests)/[\w./-]+\.py)", re.IGNORECASE)
_NON_MODIFICARE = re.compile(r"\bnon\s+(?:modificare|toccare)\s+altri\s+file\b", re.IGNORECASE)


def ammessi(task: str) -> set[str] | None:
    """File che l'ordine permette di scrivere, o None se l'ordine non è del tipo «crea SOLO … non modificare altri»."""
    if not (_CREA_SOLO.search(task or "") and _NON_MODIFICARE.search(task or "")):
        return None
    citati = set(ordine_gia_fatto.file_citati(task)) | set(_NUOVO.findall(task))
    return citati or None


def messaggio(percorso: str, consentiti: set[str]) -> str:
    """Perché il blocco su `percorso` è stato scartato, in italiano semplice."""
    return (f"{percorso}: l'ordine dice di creare SOLO {', '.join(sorted(consentiti))} e di non modificare altri file; "
            "questo file esiste già e non si tocca. Scrivi solo i file nuovi (blocco FILE con SEARCH vuoto).")
