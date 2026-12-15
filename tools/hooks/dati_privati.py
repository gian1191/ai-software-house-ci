#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit): niente cartelle di utente vere o altri dati privati nei file."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import comune
from tools import dati_privati

SALTA = (".git/", "/runs/", "/.venv/")


def decidi(percorso, testo):
    if not testo or any(parte in percorso for parte in SALTA):
        return None
    trovati = dati_privati.casi(testo, percorso)
    return ("blocca", dati_privati.messaggio(percorso or "il testo", trovati)) if trovati else None


def da_evento(evento):
    # B57: NotebookEdit porta il testo in `new_source` e il percorso in `notebook_path`
    testo = comune.campo(evento, "new_string") or comune.campo(evento, "content") or comune.campo(evento, "new_source")
    return decidi(comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path"), testo)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")  # K05: nel dubbio ferma
