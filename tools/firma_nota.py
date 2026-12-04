"""Nota «FIRMA-SEARCH»: segna nello stato della fila le sessioni ferme per troppi errori SEARCH."""
from __future__ import annotations

from typing import Iterable

from tools import firma_errore

NOTA = "FIRMA-SEARCH"


def nota(eventi: Iterable[dict]) -> str:
    """«FIRMA-SEARCH n» se la sessione ha raggiunto la soglia, altrimenti stringa vuota."""
    elenco = list(eventi)
    if not firma_errore.da_fermare(elenco):
        return ""
    return f"{NOTA} {firma_errore.firma_sessione(elenco)['SEARCH']}"


def firme_ultimi_ordini(righe_stato: Iterable[str]) -> list[bool]:
    """Per ogni riga «finito», in ordine: vero se porta la nota."""
    return [NOTA in riga for riga in righe_stato if ": finito " in riga]


def da_spezzare(righe_stato: Iterable[str]) -> list[str]:
    """Ordini la cui ultima riga porta la nota: vanno allo spezzatore."""
    ultime: dict[str, str] = {}
    for riga in righe_stato:
        nome, separatore, resto = riga.partition(":")
        if separatore:
            ultime[nome.strip()] = resto
    return [nome for nome, resto in ultime.items() if NOTA in resto]
