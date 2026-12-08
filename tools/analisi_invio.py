"""Manda un lavoro sulla copia pubblica per la sola analisi di Sonar."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tools import controlli_pubblici, promozione_pubblica as copia, sonar_copertura


def tema(cartella: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", cartella.resolve().name)


def invia(albero: str, ramo: str, esegui=subprocess.run) -> tuple[str, int]:
    """(commit, numero PR) sulla copia; CoperturaNonLetta se l'invio non riesce."""
    try:
        r = esegui([str(copia.SCRIPT), "--candidata", albero, "--ramo", ramo],
                   capture_output=True, text=True, timeout=copia.TEMPO_SCRIPT, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise sonar_copertura.CoperturaNonLetta(f"lo script della copia non risponde ({type(errore).__name__})") from errore
    commit, pr = copia.CANDIDATA.search(r.stdout), controlli_pubblici.PR_COPIA.search(r.stdout)
    if not commit or not pr:
        righe = (r.stdout.strip() or r.stderr.strip()).splitlines()
        dettaglio = righe[-1] if righe else "nessuna spiegazione"
        raise sonar_copertura.CoperturaNonLetta(f"invio alla copia non riuscito: {dettaglio}")
    return commit[1], int(pr[1])
