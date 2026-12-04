"""Spostamento o eliminazione sicura di un ordine: prima la copia, mai sovrascrivere."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from tools import percorso_sicuro


def libero(percorso: Path) -> Path:
    """Il percorso, o una variante numerata se esiste già: non si sovrascrive mai nulla."""
    scelto, numero = percorso, 1
    while scelto.exists():
        numero += 1
        scelto = percorso.with_name(f"{percorso.stem}.{numero}{percorso.suffix}")
    return scelto


def copia_di_sicurezza(file: Path, relativo: str, copia: Path) -> None:
    di_copia = percorso_sicuro.dentro(copia / time.strftime("%Y%m%d") / relativo, copia)
    di_copia.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(file, libero(di_copia))


def elimina(file: Path, relativo: str, copia: Path) -> None:
    """Toglie l'ordine, dopo averne fatto la copia di sicurezza."""
    copia_di_sicurezza(file, relativo, copia)
    file.unlink()


def sposta(file: Path, relativo: str, cartella: Path, copia: Path) -> str:
    """Copia di sicurezza e poi spostamento in `cartella`; restituisce il percorso relativo di arrivo."""
    copia_di_sicurezza(file, relativo, copia)
    arrivo = libero(percorso_sicuro.dentro(cartella / relativo, cartella))
    arrivo.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(file, arrivo)
    return arrivo.relative_to(percorso_sicuro.dentro(cartella, cartella)).as_posix()
