"""Dopo l'esame della copia pubblica: segnalazioni nuove di Sonar diventano un ordine di correzione in fila."""
from __future__ import annotations

import subprocess
from pathlib import Path

from tools import copertura_pubblico_auto as auto
from tools import segnalazioni_nuove, segnalazioni_ordine, sonar_copertura

ROSSO = "rosso"


def dopo_esame(esito, ramo: str, runs: Path | None = None, token: str | None = None) -> str | None:
    """Con l'esito dei controlli della copia: se è rosso per segnalazioni mette in fila la correzione."""
    if esito.stato != ROSSO or not esito.pr or segnalazioni_nuove.MARCA not in esito.motivo:
        return None
    try:
        return segnalazioni_ordine.metti_in_fila(
            ramo, esito.pr, runs or auto.CASA / "runs", token or sonar_copertura.carica_token())
    except (sonar_copertura.CoperturaNonLetta, OSError, RuntimeError, KeyError, TypeError, ValueError,
            subprocess.SubprocessError):
        return None  # la correzione automatica non deve mai nascondere il rosso vero
