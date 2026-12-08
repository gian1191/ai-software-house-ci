from __future__ import annotations

import re

from tools import revisione_firma

# Anche con il percorso o la parola `land` tra virgolette: `"tools/session_sync.sh" 'land' t`.
LAND = re.compile(r"""session_sync\.sh["']?\s+["']?land["']?(?![\w.-])""")
# Il nome del lavoro dopo `land`: testo semplice, anche tra virgolette semplici o doppie, poi fine del comando.
NOME = re.compile(r"""\s+(?:"([A-Za-z0-9][A-Za-z0-9._-]*)"|'([A-Za-z0-9][A-Za-z0-9._-]*)'|([A-Za-z0-9][A-Za-z0-9._-]*))"""
                  r"""(?=$|[\s;&|)])""")
NOME_ILLEGGIBILE = ("Non riesco a leggere il nome del lavoro dopo 'session_sync.sh land': scrivi il nome del lavoro "
                    "per esteso, senza variabili.")


def temi_del_land(comando: str) -> list[str | None]:
    """I nomi dei lavori di ogni `session_sync.sh land` nel comando; None dove il nome non si legge (variabile, $(…), niente)."""
    temi: list[str | None] = []
    for trovato in LAND.finditer(comando or ""):
        nome = NOME.match(comando, trovato.end())
        temi.append(next(g for g in nome.groups() if g) if nome else None)
    return temi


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
        None se il comando non è un 'land' o se ogni revisione è valida.
        Una tupla ("blocca", messaggio) se una revisione non è valida o il nome del lavoro non si legge.
    """
    for tema in temi_del_land(comando):
        if tema is None:  # nel dubbio si blocca: il land partirebbe senza che si sappia quale revisione guardare
            return ("blocca", NOME_ILLEGGIBILE)
        ok, motivo = revisione_firma.verifica(radice, tema, commit, impronta_diff, chiave)
        if not ok:
            return ("blocca", f"Revisione firmata non valida per '{tema}': {motivo}. Rilancia il Revisore.")
    return None
