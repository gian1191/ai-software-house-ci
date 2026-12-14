#!/usr/bin/env python3
"""Hook PreToolUse (Bash): niente comandi che cancellano lavoro o fermano programmi non propri."""
import os
import sys

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune
from tools.comandi_distruttivi_regola import decidi


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
