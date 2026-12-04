#!/usr/bin/env python3
"""Hook PreToolUse (Write): rifiuta gli ordini con nomi di file con spazi invece di trattini bassi o con troppi file."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from tools import ordine_semplice
from tools.ordine_nomi_file import messaggio

CARTELLE = ("cotti-ordini/", "/ordini/")


def decidi(percorso, testo):
    """None se va bene, ('blocca', frase) se un nome di file ha spazi."""
    if not percorso or not percorso.endswith(".txt"):
        return None
    if not any(c in percorso for c in CARTELLE) and not percorso.startswith("ordini/"):
        return None
    frase = messaggio(testo or "") or ordine_semplice.messaggio(testo or "")
    return ("blocca", frase) if frase else None


def da_evento(evento):
    return decidi(comune.campo(evento, "file_path"), comune.campo(evento, "content"))


if __name__ == "__main__":
    comune.esegui(da_evento)
