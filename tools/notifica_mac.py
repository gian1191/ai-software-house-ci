"""Unico punto da cui partono le notifiche del Mac: durante le prove non ne esce nessuna vera.

Le prove del freno mandavano sul Mac di Titolare lo stesso avviso del freno vero (5/12). Un finto `esegui`
passa sempre, così le prove possono controllare il comando; lo impone tests/test_regola_notifica_mac.py.
"""
from __future__ import annotations

import subprocess
import sys

_VERI = (subprocess.run, subprocess.Popen)


def sotto_prova(moduli=sys.modules) -> bool:
    """Vero se il processo è un `python -m unittest` (suite intera, mirata o prove di regola)."""
    spec = getattr(moduli.get("__main__"), "__spec__", None)
    return getattr(spec, "name", "").partition(".")[0] == "unittest"


def manda(comando: list[str], esegui=None, **opzioni) -> None:
    """Esegue il comando di notifica; con il vero subprocess dentro le prove non fa niente."""
    esegui = esegui or subprocess.run
    if esegui in _VERI and sotto_prova():
        return
    esegui(comando, **opzioni)
