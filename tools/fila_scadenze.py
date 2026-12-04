"""Scadenze della fila: il freno serie e i «saltato» non durano per sempre.

Senza scadenza la fila si blocca da sola: il freno si toglie solo quando finisce un ordine approvato,
ma finché è attivo non parte nessun ordine legato ai bocciati, e quello in testa viene ripreso e saltato di continuo.
Qui si decide soltanto se una riga dello stato è abbastanza vecchia. Non chiama modelli.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

DATA = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
PAUSA_SALTATO = timedelta(minutes=30)  # un ordine saltato dal freno non si riguarda prima di questo tempo
SCADENZA_FRENO = timedelta(hours=1)    # il freno cade da solo se l'ultima bocciatura è più vecchia di così


def data_della_riga(riga: str, dopo: str = "") -> datetime | None:
    """Prima data «AAAA-MM-GG hh:mm:ss» della riga (dopo la parola `dopo`, se data). None se non c'è."""
    testo = riga.split(dopo, 1)[1] if dopo and dopo in riga else riga
    trovata = DATA.search(testo)
    if not trovata:
        return None
    try:
        return datetime.strptime(trovata.group(1), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def scaduta(riga: str, durata: timedelta, adesso: datetime | None = None, dopo: str = "") -> bool:
    """Vero se la riga ha una data e da allora è passata almeno `durata`. Senza data non scade (nel dubbio si frena)."""
    quando = data_della_riga(riga, dopo)
    if quando is None:
        return False
    return (adesso or datetime.now()) - quando >= durata
