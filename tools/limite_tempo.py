"""Manda avanti un comando e lo ferma da solo (con i suoi figli) se supera un tempo massimo."""

from __future__ import annotations

import os
import signal
import subprocess
import sys

CODICE_SCADUTO = 124


def esegui_con_limite(argv: list[str], secondi: int, env: dict | None = None) -> int:
    """Codice di uscita del comando, oppure CODICE_SCADUTO se supera i secondi indicati."""
    p = subprocess.Popen(argv, env=env, start_new_session=True)
    try:
        return p.wait(timeout=secondi)
    except subprocess.TimeoutExpired:
        gruppo = os.getpgid(p.pid)
        os.killpg(gruppo, signal.SIGTERM)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(gruppo, signal.SIGKILL)
            p.wait()
        print(f"Fermato dopo {secondi} secondi: tempo massimo superato", file=sys.stderr)
        return CODICE_SCADUTO
