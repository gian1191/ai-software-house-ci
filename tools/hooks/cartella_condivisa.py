#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit): niente modifiche nel checkout condiviso."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = ("Questa è la cartella condivisa: non si modifica. Crea la tua cartella di lavoro con "
          "tools/session_sync.sh start <tema> e lavora lì.")
LIBERI = ("runs/", "work/")


def decidi(percorso_relativo, e_worktree_collegato, ha_session_sync):
    if not ha_session_sync or e_worktree_collegato:
        return None
    if percorso_relativo.startswith(LIBERI):
        return None
    return ("blocca", MOTIVO)


def da_evento(evento):
    percorso = comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path")
    if not percorso:
        return None
    cartella = os.path.dirname(percorso)
    while cartella and not os.path.isdir(cartella):
        cartella = os.path.dirname(cartella)
    radice = comune.git(cartella, "rev-parse", "--show-toplevel")
    if not radice:
        return None
    git_dir = comune.git(cartella, "rev-parse", "--path-format=absolute", "--git-dir")
    comune_dir = comune.git(cartella, "rev-parse", "--path-format=absolute", "--git-common-dir")
    relativo = os.path.relpath(os.path.realpath(percorso), os.path.realpath(radice))
    return decidi(relativo, git_dir != comune_dir,
                  os.path.exists(os.path.join(radice, "tools", "session_sync.sh")))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
