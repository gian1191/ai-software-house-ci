"""Numeri delle PR non più aperte (chiuse o unite), con cache breve. Serve a non mostrare in coda il lavoro finito."""

from __future__ import annotations

import json
import subprocess
import time

SCADENZA = 120
_cache: tuple[float, set[int]] | None = None


def numeri(esegui=subprocess.run, ora=time.time, scadenza: int = SCADENZA) -> set[int]:
    """Insieme dei numeri di PR con stato diverso da aperta. In errore di gh: insieme vuoto (non nascondo nulla)."""
    global _cache
    if _cache and ora() - _cache[0] < scadenza:
        return _cache[1]
    try:
        r = esegui(["gh", "pr", "list", "--state", "all", "--limit", "300", "--json", "number,state"],
                   capture_output=True, text=True, timeout=20, check=False)
        if r.returncode != 0:
            return set()
        dati = json.loads(r.stdout or "[]")
        if not isinstance(dati, list):
            return set()
    except (OSError, ValueError, subprocess.SubprocessError):
        return set()
    fatte = {int(p["number"]) for p in dati if isinstance(p, dict) and p.get("state") != "OPEN" and str(p.get("number", "")).isdigit()}
    _cache = (ora(), fatte)
    return fatte
