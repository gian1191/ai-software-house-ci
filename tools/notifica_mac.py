"""Unico punto da cui partono le notifiche del Mac: durante le prove non ne esce nessuna vera.

Le prove del freno mandavano sul Mac di Titolare lo stesso avviso del freno vero (5/12). Due barriere: durante le
prove `osascript` nel PATH è quello finto di tools/senza_notifiche (lo ereditano script shell e sottoprocessi), e
`manda` non usa mai il vero subprocess. Un finto `esegui` passa sempre; lo impone tests/test_regola_notifica_mac.py.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_VERI = (subprocess.run, subprocess.Popen)
FINTI = Path(__file__).resolve().parent / "senza_notifiche"


def sotto_prova(moduli=sys.modules) -> bool:
    """Vero se il processo è un `python -m unittest` (suite intera, mirata o prove di regola)."""
    spec = getattr(moduli.get("__main__"), "__spec__", None)
    return getattr(spec, "name", "").partition(".")[0] == "unittest"


def zittisci(ambiente=os.environ) -> None:
    """Mette l'osascript finto davanti nel PATH: vale anche per tutto ciò che parte da questo processo."""
    parti = ambiente.get("PATH", os.defpath).split(os.pathsep)
    ambiente["PATH"] = os.pathsep.join([str(FINTI), *(p for p in parti if p != str(FINTI))])


def manda(comando: list[str], esegui=None, **opzioni) -> None:
    """Esegue il comando di notifica; con il vero subprocess dentro le prove non fa niente."""
    esegui = esegui or subprocess.run
    if esegui in _VERI and sotto_prova():
        return
    esegui(comando, **opzioni)
