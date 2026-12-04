#!/usr/bin/env python3
"""Hook Stop: pulizia automatica di rami e PR già in main."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


def decidi(righe):
    if not righe:
        return None
    return ("avvisa", "Pulizia automatica: " + " ".join(righe))


def da_evento(evento):
    if evento.get("hook_event_name") != "Stop":
        return None
    if evento.get("stop_hook_active"):
        return None
    cwd = evento.get("cwd")
    if comune.git(cwd, "rev-parse", "--is-inside-work-tree") != "true":
        return None
    segno = Path(comune.stato_dir()) / "pulizia-automatica"
    if segno.exists():
        try:
            mtime = segno.stat().st_mtime
        except OSError:
            mtime = 0
        if time.time() - mtime < 600:
            return None
    segno.touch()
    radice = Path(__file__).resolve().parents[2]
    if str(radice) not in sys.path:
        sys.path.insert(0, str(radice))
    from tools import pulizia_automatica as pulizia
    lavori = pulizia.piano(Path(cwd))
    if os.environ.get("PULIZIA_SOLO_ELENCO"):
        return decidi([f"toglierei {l['ramo']}." for l in lavori])
    return decidi(pulizia.esegui(lavori, Path(cwd), scrivi=lambda _t: None))


if __name__ == "__main__":
    comune.esegui(da_evento)
