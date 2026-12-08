"""Scorciatoia: cartella degli ordini senza dover passare runs_dir."""
from __future__ import annotations

from pathlib import Path

from tools.percorsi_ordini import cartella_ordini as _cartella_ordini


def cartella_ordini(runs_dir: Path | None = None) -> Path:
    """Cartella degli ordini; se runs_dir manca usa la cartella runs/ del repo."""
    base = Path(runs_dir) if runs_dir is not None else Path(__file__).resolve().parent.parent / "runs"
    return _cartella_ordini(base)

