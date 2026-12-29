"""Controllo deterministico prima del modello: la PR contiene solo file vuoti?

Un file vuoto è di 0 byte o fatto solo di spazi. Le cancellazioni non contano.
"""
from __future__ import annotations

import re
import subprocess

_TEMA_VALIDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,120}")
FEEDBACK = "La PR contiene solo file vuoti: niente da unire"


def _git(radice: str, *argomenti: str) -> bytes | None:
    try:
        res = subprocess.run(["git", "-C", radice, *argomenti], capture_output=True, timeout=60, check=False)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return res.stdout if res.returncode == 0 else None


def solo_file_vuoti(radice: str, tema: str) -> bool:
    """True se tutti i file aggiunti o cambiati da ai/<tema> sono vuoti (almeno uno)."""
    # il tema arriva da fuori e finisce negli argomenti di git: niente trattino iniziale, niente «..», niente spazi
    if not isinstance(tema, str) or not _TEMA_VALIDO.fullmatch(tema) or ".." in tema:
        return False
    elenco = _git(radice, "diff", "--name-status", "-z", "--no-renames", f"origin/main...ai/{tema}")
    if not elenco:
        return False
    campi = elenco.decode("utf-8", "replace").split("\0")
    cambiati = [campi[i + 1] for i in range(0, len(campi) - 1, 2) if not campi[i].startswith("D")]
    if not cambiati:
        return False
    for nome in cambiati:
        contenuto = _git(radice, "show", f"ai/{tema}:{nome}")
        if contenuto is None or contenuto.strip():
            return False
    return True
