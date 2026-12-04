"""Modulo per il controllo dello spazio su disco.

Fornisce funzioni per leggere lo spazio libero/totale, classificare il livello
(ok/attenzione/critico) e formattare una riga leggibile.
"""
import shutil
import sys
from typing import Tuple


def livello_spazio(
    libero_gb: float,
    totale_gb: float,
    soglia_attenzione_gb: float = 20.0,
    soglia_critica_gb: float = 8.0,
) -> str:
    """Restituisce il livello di spazio: 'ok', 'attenzione' o 'critico'.

    Args:
        libero_gb: Spazio libero in GB.
        totale_gb: Spazio totale in GB.
        soglia_attenzione_gb: Soglia sotto cui scatta 'attenzione' (default 20 GB).
        soglia_critica_gb: Soglia sotto cui scatta 'critico' (default 8 GB).

    Returns:
        'critico' se libero_gb < soglia_critica_gb o totale_gb <= 0,
        'attenzione' se libero_gb < soglia_attenzione_gb,
        altrimenti 'ok'.
    """
    if totale_gb <= 0:
        return "critico"
    if libero_gb < soglia_critica_gb:
        return "critico"
    if libero_gb < soglia_attenzione_gb:
        return "attenzione"
    return "ok"


def riga_spazio(libero_gb: float, totale_gb: float) -> str:
    """Formatta una riga descrittiva dello spazio su disco.

    Esempio: "Disco: 55.0 GB liberi su 228.0 GB (ok)"

    Args:
        libero_gb: Spazio libero in GB.
        totale_gb: Spazio totale in GB.

    Returns:
        Stringa formattata con una cifra decimale e il livello tra parentesi.
    """
    livello = livello_spazio(libero_gb, totale_gb)
    return f"Disco: {libero_gb:.1f} GB liberi su {totale_gb:.1f} GB ({livello})"


def leggi_spazio(percorso: str = ".") -> Tuple[float, float]:
    """Legge lo spazio libero e totale del disco nel percorso dato.

    Args:
        percorso: Percorso da controllare (default directory corrente).

    Returns:
        Tupla (libero_gb, totale_gb) con 1 GB = 1024**3 byte.
    """
    usage = shutil.disk_usage(percorso)
    gb = 1024 ** 3
    libero_gb = usage.free / gb
    totale_gb = usage.total / gb
    return (libero_gb, totale_gb)


def riga_spazio_attuale(percorso: str = ".") -> str:
    """Restituisce la riga formattata per lo spazio attuale del percorso.

    Args:
        percorso: Percorso da controllare (default directory corrente).

    Returns:
        Stringa formattata come riga_spazio().
    """
    libero_gb, totale_gb = leggi_spazio(percorso)
    return riga_spazio(libero_gb, totale_gb)


if __name__ == "__main__":
    riga = riga_spazio_attuale()
    print(riga)
    # Esce con codice 1 se critico, 0 altrimenti
    libero_gb, totale_gb = leggi_spazio()
    livello = livello_spazio(libero_gb, totale_gb)
    sys.exit(1 if livello == "critico" else 0)
