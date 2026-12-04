"""Instradamento HTTP per le notifiche dell'ufficio.

Questo modulo è il «cervello» che decide come rispondere alle richieste
sugli endpoint /api/notifiche*. Delega il lavoro a tools.notifiche.
"""
import json
from pathlib import Path
from tools import notifiche


def gestisci(metodo: str, percorso: str, runs_dir, corpo_grezzo: bytes = b"") -> tuple[int, dict] | None:
    """
    Instrada le richieste HTTP per le notifiche.

    Ritorna:
    - (200, dict) per GET /api/notifiche e POST /api/notifiche/letta|tutte
    - None per qualsiasi altro metodo/percorso (il chiamante farà 404)
    """
    file_notifiche = str(Path(runs_dir) / ".notifiche.json")

    if metodo == "GET" and percorso == "/api/notifiche":
        return (200, notifiche.risposta_elenco(file_notifiche))

    if metodo == "POST" and percorso in ("/api/notifiche/letta", "/api/notifiche/tutte"):
        try:
            corpo = json.loads(corpo_grezzo or b"{}")
        except (json.JSONDecodeError, ValueError):
            corpo = None
        azione = percorso.rsplit("/", 1)[1]  # "letta" o "tutte"
        return (200, notifiche.risposta_azione(file_notifiche, azione, corpo))

    return None
