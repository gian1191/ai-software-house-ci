#!/usr/bin/env python3
"""Hook PreToolUse (Write, Edit, Bash): uno script esterno che pubblica con `land` deve avere le tre guardie.

Gli script fuori dal repo (~/.house-notify, ~/house-rilanci, ~/Library/Application Support/...) girano fuori da
Claude e non passano dagli altri hook. Se contengono `session_sync.sh ... land`, per essere creati devono avere:
1. il controllo del verde pubblico: `verde_pubblico_prova controlla`;
2. TEST_CMD con i soli moduli toccati (il land predefinito lancia la suite intera);
3. una notifica Mac (osascript o terminal-notifier) per l'esito, perché nessuno resta ad aspettare.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

CARTELLE = re.compile(r"(?:\.house-notify|house-rilanci|Application Support/[^/\s]*avviso|\.house-rilanci)")
LAND = re.compile(r"session_sync\.sh\s+(?:\S+\s+)*?land\b")
GUARDIE = (
    (re.compile(r"verde_pubblico_prova\s+controlla"), "il controllo `python -m tools.verde_pubblico_prova controlla <tema> <sha> <radice>` prima del land"),
    (re.compile(r"\bTEST_CMD="), "TEST_CMD con i soli moduli toccati (python a percorso completo)"),
    (re.compile(r"osascript|terminal-notifier"), "una notifica Mac (osascript) con l'esito"),
)


def mancanti(testo):
    return [nome for regola, nome in GUARDIE if not regola.search(testo)]


def decidi(percorso, testo):
    if not CARTELLE.search(percorso or "") and not CARTELLE.search(testo or ""):
        return None
    if not LAND.search(testo or ""):
        return None
    manca = mancanti(testo)
    if not manca:
        return None
    return ("blocca", "Script di pubblicazione incompleto. Manca: " + "; ".join(manca) + ".")


def da_evento(evento):
    dati = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    percorso = str(dati.get("file_path") or "")
    testo = str(dati.get("content") or dati.get("new_string") or dati.get("command") or "")
    return decidi(percorso, testo)


if __name__ == "__main__":
    comune.esegui(da_evento)
