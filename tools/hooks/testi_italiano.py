#!/usr/bin/env python3
"""Hook PostToolUse (Edit, Write): gli ordini alla casa sono in italiano semplice e si aprono con la spiegazione."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

INGLESI = {"the", "and", "with", "should", "must", "this", "that", "for", "from", "when"}
ITALIANE = {"il", "la", "che", "per", "con", "non", "una", "di", "e", "un"}


def decidi(percorso, testo, intero=True):
    if "runs/cotti-ordini/" not in percorso or not percorso.endswith(".txt") or not testo.strip():
        return None
    parole = re.findall(r"[a-zàèéìòù']+", testo.lower())
    inglesi = sum(p in INGLESI for p in parole)
    italiane = sum(p in ITALIANE for p in parole)
    azione = "blocca" if intero else "avvisa"  # un pezzo di file (Edit) è spesso solo codice
    if inglesi * 4 > italiane:
        return (azione, "Il testo sembra inglese: scrivilo in italiano semplice.")
    inizio = testo[:300].lower()
    if intero and not any(p in inizio for p in ("cambia", "perché", "perche", "modifica", "serve")):
        return ("blocca", "L'ordine deve aprirsi con una spiegazione in italiano semplice (cosa cambia e perché).")
    return None


def da_evento(evento):
    intero = comune.campo(evento, "content")
    return decidi(comune.campo(evento, "file_path"), intero or comune.campo(evento, "new_string"),
                  bool(intero))


if __name__ == "__main__":
    comune.esegui(da_evento)
