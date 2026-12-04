#!/usr/bin/env python3
"""Hook PreToolUse (Bash): Claude non scavalca il blocco «copertura e sicurezza non devono peggiorare»."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

FORZA = re.compile(r"promuovi\b[^;&|\n]*--accetto-peggioramento")
SALTA_LAND = re.compile(r"\b(?:SKIP_CHECKS|SONAR_CORREZIONE)=1\b[^;&|\n]*session_sync\.sh\s+land")
SENZA_PROVE = re.compile(r"promuovi\b[^;&|\n]*--senza-(prove|ci)")


def decidi(comando):
    if FORZA.search(comando) or SALTA_LAND.search(comando):
        return ("chiedi", "Questo comando scavalca il blocco di Titolare: copertura e sicurezza non devono peggiorare. "
                "Va avanti solo se lo confermi tu.")
    if SENZA_PROVE.search(comando):
        return ("avvisa", "Salti prove o CI, ma il blocco su copertura e sicurezza (Sonar) resta attivo.")
    return None


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento)
