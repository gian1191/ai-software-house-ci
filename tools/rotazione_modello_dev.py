"""Se il modello risponde nel formato sbagliato, il tentativo dopo lo fa un altro modello della catena."""
from __future__ import annotations


def catena_ruotata(catena: list[str], passi: int = 1) -> list[str]:
    """Stessa catena con i primi `passi` modelli spostati in fondo; con un solo modello non cambia niente."""
    elenco = list(catena or [])
    if len(elenco) < 2 or passi <= 0:
        return elenco
    passi = passi % len(elenco)
    return elenco[passi:] + elenco[:passi]
