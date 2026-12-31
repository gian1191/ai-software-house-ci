"""Dice se la suite di main è rossa sul commit di main di adesso (esito scritto da tools/suite_a_pezzi)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

FILE_ESITO = Path("runs/suite-su-main.txt")
_RIGA = re.compile(r"main ([0-9a-f]{7,40}): suite (VERDE|ROSSO)")


def sha_origin_main() -> str | None:
    """Commit di origin/main in questo checkout; None se git non risponde."""
    try:
        esito = subprocess.run(
            ["git", "rev-parse", "origin/main"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return esito.stdout.strip() if esito.returncode == 0 and esito.stdout.strip() else None


def main_rosso(file: Path = FILE_ESITO, sha_main: str | None = None) -> bool:
    """Vero solo se l'ultimo esito è ROSSO ed è proprio sul commit attuale di origin/main.

    Appena main si muove (per esempio arriva la correzione) l'esito vecchio non vale più:
    nel dubbio False, così la casa non resta ferma per un esito vecchio."""
    try:
        righe = [_RIGA.search(r) for r in Path(file).read_text(encoding="utf-8").splitlines()]
    except OSError:
        return False
    trovate = [r for r in righe if r]
    if not trovate or trovate[-1].group(2) != "ROSSO":
        return False
    attuale = sha_main if sha_main is not None else sha_origin_main()
    return bool(attuale and attuale.startswith(trovate[-1].group(1)))
