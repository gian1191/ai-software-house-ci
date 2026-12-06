"""Unico punto da cui partono le notifiche del Mac: durante le prove non ne esce nessuna vera.

Le prove del freno mandavano sul Mac di Titolare lo stesso avviso del freno vero (5/12). Due barriere: durante le
prove `osascript` nel PATH è quello finto di tools/senza_notifiche (lo ereditano script shell e sottoprocessi), e
`manda` non usa mai il vero subprocess. Un finto `esegui` passa sempre; lo impone tests/test_regola_notifica_mac.py.
"""
from __future__ import annotations

import os
import re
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


TELEGRAM = Path.home() / ".house-notify" / "telegram_notifica.py"


def titolo_e_testo(comando: list[str]) -> tuple[str, str] | None:
    """(titolo, testo) di un comando osascript di notifica, nella forma con argomenti o con lo script dentro."""
    if "on run argv" in comando and len(comando) >= 2:
        return comando[-1], comando[-2]
    trovato = re.search(r'display notification (?:"(.*?)"|(\S.*?)) with title "(.*?)"', " ".join(comando[2:3]))
    return (trovato.group(3), trovato.group(1) or trovato.group(2)) if trovato else None


def verso_telegram(comando: list[str], esegui=subprocess.run) -> None:
    """Gira la stessa notifica allo script Telegram (che filtra e raggruppa). Mai un errore verso chi chiama."""
    voce = titolo_e_testo(comando)
    if not voce or not TELEGRAM.exists() or sotto_prova():
        return
    try:
        esegui([str(TELEGRAM), "invia", *voce], check=False, timeout=10, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        pass


def manda(comando: list[str], esegui=None, **opzioni) -> None:
    """Esegue il comando di notifica; con il vero subprocess dentro le prove non fa niente."""
    esegui = esegui or subprocess.run
    if esegui in _VERI and sotto_prova():
        return
    esegui(comando, **opzioni)
    if esegui in _VERI:
        verso_telegram(comando)
