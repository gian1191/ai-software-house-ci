"""Voto della copia pubblica: Quality Gate di Sonar più il conto delle segnalazioni nuove."""
from __future__ import annotations

from tools import controlli_pubblici, segnalazioni_nuove, sonar_copertura


def voto_pieno(numero: int, commit: str) -> str | None:
    """«OK» solo con Quality Gate OK e zero segnalazioni nuove: il Gate da solo le lascia passare."""
    voto = controlli_pubblici.gate_di(numero, commit)
    if voto is None:
        return None
    trovate = segnalazioni_nuove.motivo(sonar_copertura.carica_token(), numero)
    return f"{voto}, con {trovate}" if trovate else voto
