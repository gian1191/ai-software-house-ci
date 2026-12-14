#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Read, Edit, Write, NotebookEdit): protegge runs/revisioni, revisore.key e .config/ai-house."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

PROTETTI = ("runs/revisioni", "revisore.key", ".config/ai-house")
SEGRETI = ("revisore.key", ".config/ai-house")  # non si leggono neppure: con la chiave si firma da soli

COMANDO_REVISORE = re.compile(r"^\s{0,5}(?:\S{0,200}python\S{0,50})\s{1,5}(?:-m\s{1,5}tools\.revisore|\S{0,200}tools/revisore\.py)\s{1,5}[A-Za-z0-9][A-Za-z0-9._-]{0,100}\s{0,5}$")

LETTURA_SEMPLICE = re.compile(r"(?:ls|cat|head|tail|stat)(?: +-[A-Za-z0-9]+){0,5} +runs/revisioni(?:/[A-Za-z0-9._/-]*)? *")

MOTIVO = "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>."


def decidi(strumento, percorso, comando):
    strumento = strumento or ""
    percorso = percorso or ""
    comando = comando or ""
    if strumento in ("Edit", "Write", "NotebookEdit"):
        if any(p in percorso for p in PROTETTI):
            return ("blocca", MOTIVO)
    if strumento == "Read" and any(p in percorso for p in SEGRETI):
        return ("blocca", MOTIVO)
    if strumento == "Bash":
        if LETTURA_SEMPLICE.fullmatch(comando) and ".." not in comando and "revisore.key" not in comando and ".config/ai-house" not in comando:
            return None  # permesso: lettura semplice
        if any(p in comando for p in PROTETTI) and not COMANDO_REVISORE.match(comando):
            return ("blocca", MOTIVO)
    return None


def da_evento(evento):
    if not isinstance(evento, dict):
        return None
    strumento = evento.get("tool_name", "")
    tool_input = evento.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    percorso = tool_input.get("file_path")
    if percorso is None:
        percorso = tool_input.get("notebook_path")
    comando = tool_input.get("command")
    return decidi(strumento, percorso if isinstance(percorso, str) else (percorso or ""),
                 comando if isinstance(comando, str) else (comando or ""))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
