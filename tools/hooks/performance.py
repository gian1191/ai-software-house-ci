#!/usr/bin/env python3
"""Hook PreToolUse (Bash): controlla carico Mac e sessioni casa attive prima di lanciare lavori pesanti."""
import importlib.util
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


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


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if not comando:
        return None

    # Motivo occupato da load_guard.busy_reason() alla radice del progetto
    motivo_occupato = ""
    try:
        cwd = evento.get("cwd") or "."
        radice = comune.git(cwd, "rev-parse", "--show-toplevel")
        if radice:
            load_guard_path = os.path.join(radice, "tools", "load_guard.py")
            if os.path.exists(load_guard_path):
                spec = importlib.util.spec_from_file_location("load_guard", load_guard_path)
                if spec and spec.loader:
                    modulo = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(modulo)
                    motivo_occupato = modulo.busy_reason() or ""
    except Exception:
        motivo_occupato = ""

    # Righe processi solo se il comando lancia la casa
    righe_processi = []
    if "casa" in _lavori(comando):
        try:
            proc = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True, timeout=5)
            if proc.returncode == 0:
                righe_processi = proc.stdout.strip().split("\n")
        except Exception:
            righe_processi = []

    return decidi(comando, motivo_occupato, righe_processi)


if __name__ == "__main__":
    comune.esegui(da_evento)
