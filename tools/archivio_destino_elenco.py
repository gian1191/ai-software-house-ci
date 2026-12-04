"""Elenco per l'Ufficio: che fine ha fatto ogni lavoro archiviato."""
from __future__ import annotations

from pathlib import Path

from tools import archivio_destino_lavoro as lavoro
from tools import pulizia_sessioni_archivia as pa

SENZA_SCELTA = {pa.SUPERATA: "già fatto", pa.SCARTATA: "da decidere al prossimo giro",
                pa.IN_FILA: "in attesa", pa.RIMESSA: "spezzatore"}
MASSIMO = 30


def elenco(runs: Path) -> list[dict]:
    """Le voci più recenti per prime."""
    destini = lavoro.leggi_destini(Path(runs))
    righe = []
    for voce in reversed(pa.leggi_registro(Path(runs))):
        scelta = destini.get(voce["sessione"], {})
        righe.append({"sessione": voce["sessione"], "ordine": voce["ordine"] or "sconosciuto",
                      "destino": scelta.get("destino") or SENZA_SCELTA.get(voce["tipo"], voce["tipo"]),
                      "perche": scelta.get("perche") or voce["motivo"], "scadenza": voce["scadenza"]})
    return righe[:MASSIMO]
