#!/usr/bin/env python3
"""Hook PostToolUse (Edit|Write|Bash): se Claude tocca la fila della casa, i rifacimenti tornano in testa."""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from tools import fila_precedenza
from tools.percorsi_ordini import cartella_ordini

AVVISO = "Regola di Titolare: i rifacimenti («rilavora-…») vanno sempre in cima alla fila. Li ho spostati in testa."


def riguarda_la_fila(evento):
    return comune.campo(evento, "file_path").endswith("/fila.txt") or "fila.txt" in comune.campo(evento, "command")


def da_evento(evento):
    if not riguarda_la_fila(evento):
        return None
    comuni = comune.git(evento.get("cwd"), "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not comuni:
        return None
    fila = cartella_ordini(Path(comuni).parent / "runs") / "fila.txt"
    return ("avvisa", AVVISO) if fila_precedenza.riordina(fila) else None


if __name__ == "__main__":
    comune.esegui(da_evento)
