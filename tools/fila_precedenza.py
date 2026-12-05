"""I rifacimenti passano davanti: le righe «rilavora-…» della fila vengono prima delle altre (regola di Titolare).

La usano la casa (`fila_prossimo`, a ogni scelta) e Claude Code (hook `rifacimenti_in_testa`).
"""
from __future__ import annotations

from pathlib import Path


def e_rifacimento(riga: str) -> bool:
    return riga.strip().startswith("rilavora-")


def _attiva(riga: str) -> bool:
    return bool(riga.strip()) and not riga.strip().startswith("#")


def rifacimenti_prima(righe: list[str]) -> list[str]:
    """Stesse righe, con i rifacimenti in testa; dentro i due gruppi l'ordine del file non cambia."""
    return sorted(righe, key=lambda riga: not e_rifacimento(riga))


def sposta(testo: str) -> str:
    """Testo della fila con i rifacimenti rimasti indietro spostati prima del primo ordine nuovo."""
    righe = testo.splitlines()
    primo = next((i for i, r in enumerate(righe) if _attiva(r) and not e_rifacimento(r)), len(righe))
    indietro = [r for r in righe[primo:] if e_rifacimento(r)]
    if not indietro:
        return testo
    resto = [r for r in righe[primo:] if not e_rifacimento(r)]
    return "\n".join([*righe[:primo], *indietro, *resto]) + "\n"


def riordina(fila: Path) -> int:
    """Riscrive la fila se serve; ritorna quanti rifacimenti ha spostato (0 anche se il file non si può usare)."""
    try:
        testo = fila.read_text(encoding="utf-8")
        nuovo = sposta(testo)
        if nuovo == testo:
            return 0
        provvisorio = fila.with_name(f"{fila.name}.nuovo")
        provvisorio.write_text(nuovo, encoding="utf-8")
        provvisorio.replace(fila)
    except OSError:
        return 0
    return sum(1 for prima, dopo in zip(testo.splitlines(), nuovo.splitlines()) if prima != dopo and e_rifacimento(dopo))
