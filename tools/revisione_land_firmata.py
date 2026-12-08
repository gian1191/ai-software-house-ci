from __future__ import annotations

import re

from tools import revisione_firma

LAND = re.compile(r"session_sync\.sh\s+land\s+([A-Za-z0-9][A-Za-z0-9._-]*)")

def controlla(comando: str, radice: str, commit: str, impronta_diff: str, chiave: bytes | None):
    """
    Controlla se un comando 'land' ha una revisione firmata valida.

    Args:
        comando: La riga di comando da controllare.
        radice: La radice del repository.
        commit: L'hash del commit corrente.
        impronta_diff: L'impronta del diff corrente.
        chiave: La chiave di firma del Revisore (bytes) o None.

    Returns:
        None se il comando non è un 'land' o se la revisione è valida.
        Una tupla ("blocca", messaggio) se la revisione non è valida.
    """
    match = LAND.search(comando)
    if match is None:
        return None

    tema = match.group(1)
    ok, motivo = revisione_firma.verifica(radice, tema, commit, impronta_diff, chiave)
    if ok:
        return None

    return ("blocca", f"Revisione firmata non valida per '{tema}': {motivo}. Rilancia il Revisore.")
