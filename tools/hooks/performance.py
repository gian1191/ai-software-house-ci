#!/usr/bin/env python3
"""Hook PreToolUse (Bash): controlla carico Mac e sessioni casa attive prima di lanciare lavori pesanti."""
import os
import re
import shlex
import subprocess
import sys
import time
from contextlib import suppress

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
import comune

RADICE = os.path.dirname(os.path.dirname(_QUI))  # la cima del progetto di questo guardiano, non quella di dove si lancia il comando
REGISTRO = "performance.log"  # nella cartella degli hook (comune.stato_dir): una riga per ogni misura non riuscita

AVVOLGENTI = ("nohup", "time", "exec", "env", "caffeinate", "sudo", "arch", "nice", "command")
CON_ARGOMENTO = ("-X", "-W", "-c", "-m")


def _lavori(comando, profondita=0):
    """Cosa il comando lancia davvero: 'casa', 'whisper', 'ffmpeg', 'test', 'coda'. Citare un nome non basta."""
    trovati = set()
    for pezzo in re.split(r"&&|\|\||;|\||&|\n|\(|\)|`", comando or ""):
        try:
            parole = shlex.split(pezzo)
        except ValueError:
            parole = pezzo.split()
        while parole and (os.path.basename(parole[0]) in AVVOLGENTI or "=" in parole[0] or
                          (parole[0].startswith("-") and len(parole) > 1)):
            parole = parole[2:] if parole[0] in ("-u", "-g", "-n") else parole[1:]
        if not parole:
            continue
        primo = os.path.basename(parole[0])
        resto = parole[1:]
        if primo in ("bash", "sh", "zsh") and "-c" in resto and profondita < 3:
            indice = resto.index("-c") + 1
            if indice < len(resto):
                trovati |= _lavori(resto[indice], profondita + 1)
        elif primo.startswith("python"):
            if "-m" in resto:
                modulo = resto[resto.index("-m") + 1:]
                if modulo[:1] == ["unittest"] and "discover" in modulo:
                    trovati.add("test")
                if modulo[:1] == ["tools.load_guard"]:
                    trovati.add("coda")
                continue
            argomenti, salta = [], False
            for parola in resto:
                if salta:
                    salta = False
                elif parola in CON_ARGOMENTO:
                    salta = True
                elif not parola.startswith("-"):
                    argomenti.append(parola)
            if argomenti and os.path.basename(argomenti[0]) == "start_house.py":
                trovati.add("casa")
            elif argomenti and os.path.basename(argomenti[0]) == "load_guard.py":
                trovati.add("coda")
        elif primo == "start_house.py":
            trovati.add("casa")
        elif primo in ("whisper", "ffmpeg"):
            trovati.add(primo)
    return trovati


def decidi(comando, motivo_occupato, righe_processi):
    comando = comando or ""
    lavori = _lavori(comando)

    # Comando che non lancia la casa né lavori pesanti
    if not lavori:
        return None

    # Se il comando passa dalla coda (tools/load_guard.py) la coda stessa regola il carico
    if "coda" in lavori:
        return None

    # Controllo sessione casa già attiva (solo per il lancio della casa)
    if "casa" in lavori:
        for riga in righe_processi:
            if "casa" in _lavori(riga):
                return ("blocca", "C'è già una sessione della casa in corso: ne parte una alla volta. Aspetta che finisca.")

    # Mac occupato
    if motivo_occupato:
        return ("blocca", f"Il Mac è troppo occupato ({motivo_occupato}): aspetta e riprova più tardi.")

    return None


def _annota(errore):
    """Una riga nel registro del guardiano: quando e che tipo di errore, mai il comando (può contenere cose private)."""
    with suppress(OSError), open(os.path.join(comune.stato_dir(), REGISTRO), "a", encoding="utf-8") as registro:
        registro.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} non riesco a misurare il carico ({errore})\n")


def _misura():
    """(perché il computer è occupato o testo vuoto, tipo dell'errore o testo vuoto).

    S19: `tools/load_guard.py` importa altri pezzi di `tools`, quindi serve la cima del progetto fra i posti dove Python
    cerca. Ci sta solo durante la misura e in fondo: un file messo in cima non passa davanti a quelli di Python. I pezzi
    caricati sono tutti protetti (ordine G53).
    """
    posti = list(sys.path)
    sys.path.append(RADICE)
    try:
        from tools import load_guard
        return load_guard.busy_reason() or "", ""
    except Exception as errore:
        return "", type(errore).__name__
    finally:
        sys.path[:] = posti


def da_evento(evento):
    comando = comune.campo(evento, "command")
    lavori = _lavori(comando)
    if not lavori or "coda" in lavori:  # un comando leggero, o già in coda, non ha bisogno della misura
        return None

    motivo_occupato, errore = _misura()
    if errore:
        _annota(errore)

    # Righe processi solo se il comando lancia la casa
    righe_processi = []
    if "casa" in lavori:
        try:
            proc = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True, timeout=5)
            if proc.returncode == 0:
                righe_processi = proc.stdout.strip().split("\n")
        except Exception:
            righe_processi = []

    esito = decidi(comando, motivo_occupato, righe_processi)
    if errore and esito is None:
        # Si passa, ma dicendolo: anche la coda usa load_guard.py, quindi fermare qui non lascerebbe nessuna strada.
        return ("avvisa", f"Guardiano del carico: non riesco a misurare il carico ({errore}). Il comando parte lo stesso: "
                          "se il computer è affaticato aspetta tu, e dillo a Titolare.")
    return esito


if __name__ == "__main__":
    comune.esegui(da_evento)
