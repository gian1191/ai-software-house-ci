"""Tetto ai file di log: un log non supera mai una dimensione massima (con una sola copia vecchia «.1»).

Serve ai log della fila e della pulizia, che altrimenti crescono senza fine.
"""

from __future__ import annotations

import os
from pathlib import Path

TETTO_PREDEFINITO = 2 * 1024 * 1024  # 2 MB


def limita(percorso: Path, massimo: int = TETTO_PREDEFINITO) -> bool:
    """Se il file supera `massimo` byte lo sposta in «<nome>.1» (sostituendo la copia precedente). True se spostato."""
    try:
        if percorso.stat().st_size <= massimo:
            return False
        os.replace(percorso, percorso.with_name(percorso.name + ".1"))
        return True
    except OSError:
        return False


def aggiungi(percorso: Path, testo: str, massimo: int = TETTO_PREDEFINITO) -> None:
    """Aggiunge `testo` al log tenendolo sotto il tetto. Non solleva mai errori: un log non deve fermare la casa."""
    try:
        limita(percorso, massimo)
        with open(percorso, "a", encoding="utf-8") as f:
            f.write(testo)
    except OSError:
        pass


def coda(percorso: Path, byte: int = 256 * 1024) -> str:
    """Ultimi `byte` byte del file come testo (vuoto se non si legge)."""
    try:
        with open(percorso, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - byte))
            return f.read().decode("utf-8", errors="ignore")
    except OSError:
        return ""


def _e_saltato(riga: str) -> bool:
    return riga.partition(":")[2].lstrip().startswith("SALTATO")


def compatta_stato(righe: list[str]) -> list[str]:
    """Toglie da fila-stato i «SALTATO» ripetuti dello stesso ordine: di una serie senza altro in mezzo resta l'ultima.

    La fila decide guardando l'ultima riga di ogni ordine, quindi il comportamento non cambia.
    """
    tenute: list[str | None] = []
    ultima_di: dict[str, int] = {}
    for riga in righe:
        nome = riga.partition(":")[0]
        precedente = ultima_di.get(nome)
        if ":" in riga and _e_saltato(riga) and precedente is not None and _e_saltato(tenute[precedente] or ""):
            tenute[precedente] = None
        tenute.append(riga)
        if ":" in riga:
            ultima_di[nome] = len(tenute) - 1
    return [r for r in tenute if r is not None]


def compatta_file(percorso: Path, applica: bool = False) -> tuple[int, int]:
    """(righe prima, righe dopo). Con `applica` scrive prima la copia «.copia» e poi il file compattato."""
    originale = percorso.read_text(encoding="utf-8")
    righe = originale.splitlines()
    nuove = compatta_stato(righe)
    if applica and len(nuove) < len(righe):
        percorso.with_name(percorso.name + ".copia").write_text(originale, encoding="utf-8")
        temporaneo = percorso.with_name(percorso.name + ".nuovo")
        temporaneo.write_text("".join(r + "\n" for r in nuove), encoding="utf-8")
        os.replace(temporaneo, percorso)
    return len(righe), len(nuove)
