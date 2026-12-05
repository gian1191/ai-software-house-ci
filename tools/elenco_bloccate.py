"""Elenca gli ordini della fila fermi in attesa dell'ok di Titolare. Non modifica nulla.

    python -m tools.elenco_bloccate
"""
from __future__ import annotations

import sys
from pathlib import Path

from tools import fila_casa, sblocca_attese

MARCATURA = "BLOCCATO-FINO-OK-TITOLARE"


def bloccate(runs_dir: Path) -> list[str]:
    """Nomi degli ordini in attesa con la marcatura, nell'ordine della fila."""
    percorso = runs_dir / fila_casa.CARTELLA / "fila.txt"
    if not percorso.is_file():
        return []
    righe = percorso.read_text(encoding="utf-8").splitlines()
    attese = (sblocca_attese.riga_in_attesa(riga) for riga in righe)
    return [attesa[0] for attesa in attese if attesa and MARCATURA in attesa[1]]


def main() -> int:
    trovate = bloccate(Path(__file__).resolve().parent.parent / "runs")
    print("\n".join(trovate) if trovate else "nessun ordine bloccato a mano")
    return 0


if __name__ == "__main__":
    sys.exit(main())
