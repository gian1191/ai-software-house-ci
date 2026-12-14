#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Edit, Write): le segnalazioni di Sonar si correggono nel codice, non si nascondono."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MESSAGGIO = ("Le segnalazioni di Sonar non si segnano come falso positivo e non si nascondono: "
             "leggi la regola e correggi il codice.")
CHIUSURE = re.compile(r"falsepositive|wontfix|false_positive|set_severity|bulk_change", re.I)
NASCONDE = re.compile(r"\bNOSONAR\b")


def decidi(comando, testo):
    """Blocca il comando che chiude una segnalazione senza correggerla e il codice con il segno che la nasconde."""
    comando = comando or ""
    if "sonar" in comando.lower() and CHIUSURE.search(comando):
        return ("blocca", MESSAGGIO)
    if NASCONDE.search(testo or ""):
        return ("blocca", MESSAGGIO)
    return None


def da_evento(evento):
    testo = comune.campo(evento, "content") or comune.campo(evento, "new_string")
    return decidi(comune.campo(evento, "command"), testo)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")  # K05: nel dubbio ferma
