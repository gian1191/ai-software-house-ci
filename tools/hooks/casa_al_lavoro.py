#!/usr/bin/env python3
"""Hook PreToolUse (Bash) e Stop: chi lancia la casa NON resta in ascolto.

Quando un comando lancia la casa il hook ricorda la sessione; a fine turno, se la casa lavora
ancora, avvisa l'utente ma lascia chiudere il turno.

Prima il turno veniva bloccato ("resta in ascolto"): ogni risveglio del Monitor rileggeva tutta
la conversazione. Misura di una settimana: una sola sessione, 108 risvegli da questo hook,
contesto fino a 961k token, 461 milioni di token. L'esito si guarda dopo, in una sessione nuova.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

LANCIO = re.compile(r"start_house\.py|catena[\w-]*\.sh|riprendi\.sh")
MOTIVO = ("La casa sta ancora lavorando: questo thread può chiudersi. L'esito si vede nell'ufficio e "
          "in runs/house-*.log; per commentarlo apri una sessione nuova (costa molto meno che restare in ascolto).")


def e_lancio(comando):
    return bool(LANCIO.search(comando or ""))


def decidi(lanciata_da_me, righe_processi, gia_avvisato):
    if gia_avvisato or not lanciata_da_me:
        return None
    attiva = any("start_house.py" in r and "grep" not in r and "tools/hooks" not in r
                 for r in righe_processi)
    return ("avvisa", MOTIVO) if attiva else None


def _processi():
    try:
        return subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True,
                              timeout=5).stdout.splitlines()
    except Exception:
        return []


def da_evento(evento):
    segno = os.path.join(comune.stato_dir(), "casa-" + re.sub(r"\W", "_", str(evento.get("session_id", "x"))))
    if evento.get("hook_event_name") == "Stop":
        return decidi(os.path.exists(segno), _processi(), bool(evento.get("stop_hook_active")))
    if e_lancio(comune.campo(evento, "command")):
        open(segno, "w").close()
    return None


if __name__ == "__main__":
    comune.esegui(da_evento)
