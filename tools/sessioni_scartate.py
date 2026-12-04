from __future__ import annotations

from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


def elenco(percorso: Path | None = None) -> set[str]:
    """Legge il file delle sessioni scartate e restituisce un set di nomi.

    Una sessione per riga (strip). Ignora righe vuote e quelle che iniziano con #.
    Se il file manca o non si legge restituisce set().
    """
    if percorso is None:
        percorso = RADICE / "runs" / "cotti-ordini" / "sessioni-scartate.txt"

    try:
        testo = percorso.read_text(encoding="utf-8")
    except OSError:
        return set()

    risultato: set[str] = set()
    for riga in testo.splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        risultato.add(riga)
    return risultato


def marca(
    sessioni: list[dict],
    scartate: set[str] | None = None,
) -> list[dict]:
    """Restituisce una nuova lista con le sessioni scartate marcate come 'chiusa'.

    Per ogni sessione il cui info["session"] è tra le scartate e il cui
    info.get("status") è uno tra "non approvata", "errore", "interrotta", "interrotta?"
    mette una copia con status="chiusa". Le altre restano identiche.
    Non modifica la lista in ingresso.
    """
    if scartate is None:
        scartate = elenco()

    stati_da_chiudere = {"non approvata", "errore", "interrotta", "interrotta?"}
    nuova_lista: list[dict] = []

    for info in sessioni:
        sessione_nome = info.get("session")
        stato = info.get("status")
        if sessione_nome in scartate and stato in stati_da_chiudere:
            nuova_lista.append(dict(info, status="chiusa"))
        else:
            nuova_lista.append(info)

    return nuova_lista
