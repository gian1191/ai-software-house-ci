"""Un blocco SEARCH/REPLACE già applicato in un ciclo prima non va rifatto né contato come errore.

Caso 225212: il Developer rimandava lo stesso blocco («aggiungi la riga dopo X») che era già nel file;
la casa lo prendeva per «nessun cambiamento» e faceva riscrivere il file intero, finché i cicli finivano.
"""
from __future__ import annotations

from pathlib import Path


def gia_presente(testo: str, search: str, replace: str) -> bool:
    """Vero se il blocco è un'aggiunta (SEARCH dentro REPLACE) e il REPLACE c'è già nel testo."""
    if not search.strip() or not replace.strip() or search == replace:
        return False
    return search in replace and replace in testo


def togli_gia_presenti(radice: Path, edits: list, normalizza) -> tuple[list, list[str]]:
    """Divide i blocchi in (da applicare, percorsi dei blocchi già presenti). Blocchi FUNZIONE/ANCORA restano."""
    da_fare: list = []
    presenti: list[str] = []
    for e in edits:
        if getattr(e, "funzione", "") or getattr(e, "ancora", ""):
            da_fare.append(e)
            continue
        percorso = Path(radice) / normalizza(e.path, radice)
        try:
            testo = percorso.read_text() if percorso.is_file() else ""
        except (OSError, UnicodeDecodeError):
            testo = ""
        if testo and gia_presente(testo, e.search, e.replace):
            presenti.append(normalizza(e.path, radice))
        else:
            da_fare.append(e)
    return da_fare, presenti
