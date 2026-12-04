"""Recupera un JSON tagliato a metà (il modello ha finito lo spazio per rispondere).

Oggi il Researcher della squadra scrive `{"risposte": [ ... ` e si ferma: il testo è buono ma manca la
chiusura, quindi `json.loads` fallisce e la squadra «non risponde». Qui si chiude quello che è aperto,
tagliando via l'ultimo pezzo incompleto se serve.
"""
from __future__ import annotations

import json
from typing import Optional

MAX_TAGLI = 500


def _chiusure(testo: str) -> str:
    """Quello che manca in fondo per chiudere stringhe, liste e oggetti aperti."""
    pila: list[str] = []
    in_stringa = False
    escape = False
    for ch in testo:
        if in_stringa:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_stringa = False
            continue
        if ch == '"':
            in_stringa = True
        elif ch in "{[":
            pila.append("}" if ch == "{" else "]")
        elif ch in "}]" and pila:
            pila.pop()
    return ('"' if in_stringa else "") + "".join(reversed(pila))


def ripara_json_troncato(testo: str) -> Optional[dict]:
    """Il dizionario recuperabile dal testo tagliato, o None se non c'è nulla da salvare."""
    inizio = testo.find("{")
    if inizio < 0:
        return None
    corrente = testo[inizio:].rstrip()
    for _ in range(MAX_TAGLI):
        try:
            dati = json.loads(corrente + _chiusure(corrente))
        except json.JSONDecodeError:
            taglio = corrente.rfind(",")
            if taglio < 0:
                return None
            corrente = corrente[:taglio].rstrip()
            continue
        return dati if isinstance(dati, dict) else None
    return None
