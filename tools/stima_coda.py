"""Modulo per registrare durate passate e stimare tempi di attesa in coda."""
from __future__ import annotations

import json
import statistics
import math
from pathlib import Path
from tools import load_guard

FILE = "durate.json"
MAX_DURATE = 10


def _percorso() -> Path:
    """Restituisce il percorso del file durate.json nella directory di load_guard."""
    return load_guard._dir() / FILE


def registra(kind: str, secondi: float) -> None:
    """
    Registra una durata per una data classe di lavoro.

    Args:
        kind: Il tipo di lavoro (es. "sviluppo", "test", "build").
        secondi: La durata in secondi. Valori sotto 5 secondi vengono ignorati.
    """
    if secondi < 5:
        return

    path = _percorso()

    # Legge il JSON esistente
    dati = {}
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as f:
                contenuto = f.read().strip()
                if contenuto:
                    dati = json.loads(contenuto)
        except (json.JSONDecodeError, OSError):
            dati = {}

    # Aggiunge la nuova durata
    if kind not in dati:
        dati[kind] = []
    dati[kind].append(secondi)

    # Mantiene solo gli ultimi MAX_DURATE valori
    if len(dati[kind]) > MAX_DURATE:
        dati[kind] = dati[kind][-MAX_DURATE:]

    # Scrive il file
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(dati, f)
    except OSError:
        # Ignora errori di scrittura
        pass


def stima_minuti(kind: str, gia_trascorsi: float = 0.0) -> int | None:
    """
    Stima i minuti rimanenti basandosi sulla mediana delle durate passate.

    Args:
        kind: Il tipo di lavoro.
        gia_trascorsi: Secondi già trascorsi per il lavoro corrente.

    Returns:
        Minuti stimati arrotondati per eccesso (minimo 1), o None se dati insufficienti.
    """
    path = _percorso()

    if not path.exists():
        return None

    try:
        with path.open("r", encoding="utf-8") as f:
            contenuto = f.read().strip()
            if not contenuto:
                return None
            dati = json.loads(contenuto)
    except (json.JSONDecodeError, OSError):
        return None

    durate = dati.get(kind, [])
    if len(durate) < 2:
        return None

    mediana = statistics.median(durate)
    secondi_rimanenti = mediana - gia_trascorsi
    if secondi_rimanenti < 0:
        secondi_rimanenti = 0

    minuti = math.ceil(secondi_rimanenti / 60)
    return max(1, minuti)

