#!/usr/bin/env python3
"""Rotte dell'ufficio per lo sblocco automatico degli ordini in attesa: stato e «Forza ora»."""
from tools import sblocca_attese


def stato(radice) -> tuple[int, dict]:
    """Ultimo esito dello sblocco, per il pannello dell'ufficio: (codice, dati)."""
    return 200, {"ultimo": sblocca_attese.ultimo_esito(radice)}


def forza_da_richiesta(radice, intestazione: str | None) -> tuple[int, dict]:
    """Risposta al clic su «Forza ora»: (codice, dati). Solo richieste dall'ufficio."""
    if intestazione != "1":
        return 400, {"ok": False, "testo": "Richiesta non valida."}
    return 200, {"ok": True, "testo": sblocca_attese.chiedi_sblocco(radice)}
