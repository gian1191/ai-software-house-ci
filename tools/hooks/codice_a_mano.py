#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write): il codice lo scrive la casa; a mano solo colla e configurazione."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

ESTENSIONI = (".py", ".js", ".ts", ".sh", ".css", ".html")
ECCEZIONI = ("/tests/", "/tools/hooks/", "/.claude/")


def decidi(percorso):
    nome = os.path.basename(percorso)
    if not percorso.endswith(ESTENSIONI) or nome.startswith("test_"):
        return None
    if any(e in percorso for e in ECCEZIONI):
        return None
    return ("avvisa", "Stai scrivendo codice a mano: il codice del progetto lo scrive la casa "
            "(ordine piccolo). Va bene solo per colla e configurazione.")


def da_evento(evento):
    return decidi(comune.campo(evento, "file_path"))


if __name__ == "__main__":
    comune.esegui(da_evento)
