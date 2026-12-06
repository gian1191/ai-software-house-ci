#!/usr/bin/env python3
"""Hook UserPromptSubmit: quando Titolare scrive «CI rossa» la sessione legge da sola la notifica.

Gli script fuori dal repo (~/.house-notify) scrivono l'esito completo in file .txt e nei loro .log.
La notifica del Mac taglia il testo: qui si passa alla sessione l'esito intero, così Titolare non deve
copiarlo. Niente rete, niente scrittura: legge solo gli ultimi file modificati.
"""
import json
import os
import re
import sys
import time
from pathlib import Path


PAROLE = re.compile(r"\bci\s+rossa\b", re.IGNORECASE)
CARTELLA = Path.home() / ".house-notify"
ORE = 24
FILE_MAX = 3
RIGHE = 15
RIGHE_LOG = 25


def _coda(percorso, righe):
    try:
        return "\n".join(percorso.read_text(encoding="utf-8", errors="replace").splitlines()[-righe:])
    except OSError:
        return ""


def esiti(cartella=None, adesso=None):
    """Gli ultimi esiti (.txt) modificati nelle ultime ORE ore, con la coda del log omonimo."""
    cartella = Path(cartella or CARTELLA)
    adesso = adesso if adesso is not None else time.time()
    try:
        recenti = [p for p in cartella.glob("*.txt") if adesso - p.stat().st_mtime < ORE * 3600]
    except OSError:
        return ""
    recenti.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    parti = []
    for p in recenti[:FILE_MAX]:
        testo = _coda(p, RIGHE)
        if not testo:
            continue
        parte = f"== {p.name} ==\n{testo}"
        log = _coda(p.with_suffix(".log"), RIGHE_LOG)
        if log:
            parte += f"\n-- ultime righe di {p.with_suffix('.log').name} --\n{log}"
        parti.append(parte)
    return "\n\n".join(parti)


def da_evento(evento):
    """None se il testo non dice «CI rossa»; altrimenti ('contesto', esiti letti dal Mac)."""
    prompt = evento.get("prompt")
    if not isinstance(prompt, str) or not PAROLE.search(prompt):
        return None
    testo = esiti()
    if not testo:
        return ("contesto", "CI rossa: nessuna notifica recente in ~/.house-notify (ultime 24 ore).")
    return ("contesto", "CI rossa: la notifica del Mac dice (esiti completi, letti dai file degli script):\n\n" + testo)


if __name__ == "__main__":
    try:
        evento = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.exit(0)
    risultato = da_evento(evento if isinstance(evento, dict) else {})
    if risultato:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": risultato[1]}}, ensure_ascii=False))
