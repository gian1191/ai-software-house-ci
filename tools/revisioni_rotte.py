#!/usr/bin/env python3
"""Rotte dell'ufficio per le revisioni: elenco dei lavori in attesa e «Conferma revisione»."""
import json

from tools import revisioni_web


def elenco(root) -> tuple[int, dict]:
    """Lavori in attesa di revisione: (codice, dati)."""
    return 200, {"lavori": revisioni_web.lavori_in_attesa(root)}


def conferma_da_richiesta(root, corpo: bytes, intestazione: str | None) -> tuple[int, dict]:
    """Risposta al clic su «Conferma revisione»: (codice, dati). Solo richieste dall'ufficio."""
    try:
        tema = json.loads(corpo or b"{}").get("tema")
    except (ValueError, AttributeError):
        tema = None
    if intestazione != "1" or not isinstance(tema, str):
        return 400, {"ok": False, "testo": "Richiesta non valida."}
    if not revisioni_web.conferma(root, tema):
        return 409, {"ok": False, "testo": "Questo lavoro non è più in attesa di revisione."}
    return 200, {"ok": True, "testo": "Via libera registrato. L'unione la fa la casa."}
