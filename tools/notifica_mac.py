"""Unico punto da cui partono le notifiche del Mac: durante le prove non ne esce nessuna vera.

Le prove del freno mandavano sul Mac di Titolare lo stesso avviso del freno vero (5/12). Due barriere: durante le
prove `osascript` nel PATH è quello finto di tools/senza_notifiche (lo ereditano script shell e sottoprocessi), e
`manda` non usa mai il vero subprocess. Un finto `esegui` passa sempre; lo impone tests/test_regola_notifica_mac.py.
C95: con il vero subprocess.run la notifica ha un tempo massimo (TEMPO_NOTIFICA, come Telegram): se il programma non
torna si va avanti e lo si scrive nel registro (stderr), così chi chiama non resta fermo per minuti.
G51: dove il programma delle notifiche del Mac non c'è (Oracle, cloud) l'avviso va lo stesso a Telegram.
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


_NOTIFICA = "display notification "
_CON_TITOLO = ' with title "'
TELEGRAM = Path.home() / ".house-notify" / "telegram_notifica.py"
TEMPO_NOTIFICA = 10  # secondi


def titolo_e_testo(comando: list[str]) -> tuple[str, str] | None:
    """(titolo, testo) di un comando osascript di notifica, nella forma con argomenti o con lo script dentro."""
    if "on run argv" in comando and len(comando) >= 2:
        return comando[-1], comando[-2]
    return _da_script(" ".join(comando[2:3]))


def _da_script(script: str) -> tuple[str, str] | None:
    """(titolo, testo) dallo script «display notification TESTO with title "TITOLO"», letto senza espressioni regolari."""
    inizio = script.find(_NOTIFICA)
    if inizio < 0:
        return None
    testo, trovato, dopo = script[inizio + len(_NOTIFICA):].partition(_CON_TITOLO)
    titolo, chiuso, _ = dopo.partition('"')
    if not trovato or not chiuso or not testo or testo[0].isspace():
        return None
    if len(testo) >= 2 and testo[0] == testo[-1] == '"':
        testo = testo[1:-1]
    return titolo, testo


def verso_telegram(comando: list[str], esegui=subprocess.run) -> None:
    """Gira la stessa notifica allo script Telegram (che filtra e raggruppa). Mai un errore verso chi chiama."""
    from tools import notifica_cliccabile

    voce = notifica_cliccabile.voce(comando) or titolo_e_testo(comando)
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
    if esegui in _VERI:
        try:
            _manda_cliccabile(comando, esegui, **opzioni)
        except OSError:  # niente notifiche del Mac su questo computer: l'avviso non deve perdersi per questo
            dove = "l'avviso va solo a Telegram" if TELEGRAM.exists() else "e manca anche Telegram: avviso non mandato"
            print(f"notifica: {Path(comando[0]).name} qui non parte, {dove}", file=sys.stderr)
        verso_telegram(comando)
    else:
        esegui(comando, **opzioni)


def _manda_cliccabile(comando: list[str], esegui, **opzioni) -> None:
    """Con terminal-notifier il clic apre il testo completo in Visual Studio Code; senza, il vecchio osascript."""
    from tools import notifica_cliccabile

    if esegui is subprocess.run:  # Popen non aspetta: il tempo massimo vale solo per run
        opzioni["timeout"] = min(opzioni.get("timeout", TEMPO_NOTIFICA), TEMPO_NOTIFICA)
    nuovo = notifica_cliccabile.sostituisci(comando)
    try:
        if nuovo:
            try:
                esegui(nuovo, **opzioni)
                return
            except OSError:
                pass
        esegui(comando, **opzioni)
    except subprocess.TimeoutExpired as scaduto:
        print(f"notifica: {Path(scaduto.cmd[0]).name} non è tornato entro {scaduto.timeout:g} secondi, vado avanti",
              file=sys.stderr)
