"""Decisioni per allineare le PR aperte della casa (regola «Meno token sprecati»).

Non esegue nulla: dice cosa fare di ogni PR e quando fermarsi. Lo script
runs/cotti-ordini/allinea-pr.sh usa questo modulo e fa i comandi.
"""

from __future__ import annotations

import re

from tools import main_rosso as _main_rosso

SALTA = {211}  # unione affidata a revisione-pr211.sh
_RAMO_CASA = re.compile(r"^ai-house/")


def da_trattare(prs: list[dict]) -> list[dict]:
    """PR della casa (ramo ai-house/*), senza quelle da saltare, dalla più vecchia."""
    scelte = [
        p for p in prs
        if _RAMO_CASA.match(p.get("headRefName", "")) and p.get("number") not in SALTA
    ]
    return sorted(scelte, key=lambda p: p["number"])


def decidi(
    commit_nuovi: int, conflitto: bool, controlli_verdi: bool, main_rosso: bool | None = None
) -> tuple[str, str]:
    """Ritorna (azione, motivo): «chiudi», «unisci» o «lascia».

    Con la suite di main rossa non si unisce: il land fallirebbe per colpa di main e la PR
    consumerebbe i suoi 3 tentativi. «lascia» non conta tentativi: si riprova al giro dopo."""
    if commit_nuovi == 0:
        return "chiudi", "il lavoro è già in main"
    if conflitto:
        return "lascia", "ha conflitti con main: decide Titolare"
    if not controlli_verdi:
        return "lascia", "test o Sonar non verdi"
    if _main_rosso.main_rosso() if main_rosso is None else main_rosso:
        return "lascia", "la suite di main è rossa: aspetto la correzione di main, nessun tentativo consumato"
    return "unisci", "pronta: controlli verdi, nessun conflitto"


def sonar_peggiorato(prima: str, dopo: str) -> bool:
    """Vero se il gate di main era verde («success») e ora non lo è più."""
    return prima == "success" and dopo != "success"
