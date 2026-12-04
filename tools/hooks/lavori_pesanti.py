#!/usr/bin/env python3
"""Hook PreToolUse (Bash): i lavori pesanti passano dalla coda di tools/load_guard.py."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = ("Lavoro pesante fuori dalla coda: passa da tools/load_guard.py "
          "(es. python -m tools.load_guard run suite -- ...).")
PESANTE = re.compile(r"unittest\s+discover|\b(whisper|ffmpeg)\b")


def decidi(comando, ha_load_guard):
    comando = comando or ""
    if not ha_load_guard or not PESANTE.search(comando):
        return None
    if "load_guard" in comando or "session_sync.sh" in comando:
        return None
    return ("chiedi", MOTIVO)


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if not PESANTE.search(comando):
        return None
    radice = comune.git(evento.get("cwd"), "rev-parse", "--show-toplevel")
    return decidi(comando, bool(radice) and os.path.exists(os.path.join(radice, "tools", "load_guard.py")))


if __name__ == "__main__":
    comune.esegui(da_evento)
