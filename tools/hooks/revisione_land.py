#!/usr/bin/env python3
"""Hook PreToolUse (Bash): `session_sync.sh land <tema>` solo se c'è la revisione firmata."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import revisione_firma, revisione_land_firmata

LAND = re.compile(r"session_sync\.sh\s+land\s+([A-Za-z0-9][A-Za-z0-9._-]*)")


def decidi(comando, temi_rivisti):
    trovato = LAND.search(comando or "")
    if not trovato or trovato.group(1) in temi_rivisti:
        return None
    tema = trovato.group(1)
    return ("blocca", f"Manca la revisione di Claude per '{tema}'. Falla (skill revisione-codice) "
            f"e poi crea runs/revisioni/{tema}.ok.")


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if "session_sync.sh" not in comando:
        return None
    git_dir = comune.git(evento.get("cwd"), "rev-parse", "--path-format=absolute", "--git-common-dir")
    radice = os.path.dirname(git_dir) if git_dir else ""
    commit = comune.git(evento.get("cwd"), "rev-parse", "HEAD")
    diff_text = comune.git(evento.get("cwd"), "diff", f"{comune.riferimento()}...HEAD") or ""
    impronta = revisione_firma.impronta(diff_text)
    chiave = revisione_firma.leggi_chiave()
    return revisione_land_firmata.controlla(comando, radice, commit, impronta, chiave)


if __name__ == "__main__":
    comune.esegui(da_evento)
