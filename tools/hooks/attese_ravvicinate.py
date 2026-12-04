#!/usr/bin/env python3
"""Hook PreToolUse: blocca attese troppo ravvicinate (ScheduleWakeup, CronCreate, Monitor, Bash)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MESSAGGIO_BLOCCO = "I controlli li fa uno script, non Claude. Intervallo minimo 20 minuti."


def _estrai_sleep(comando: str):
    """Restituisce lista di (secondi, posizione) per ogni 'sleep N' trovato nel comando."""
    # Cerca sleep seguito da numero (intero o decimale), ignora 'sleep infinity' ecc.
    pattern = re.compile(r'\bsleep\s+([0-9]+(?:\.[0-9]*)?)\b')
    return [(float(m.group(1)), m.start()) for m in pattern.finditer(comando)]


def _in_background(comando: str) -> bool:
    """Vero se il comando termina con '&' (background) fuori da virgolette/heredoc."""
    # Semplificazione: se c'è un '&' non preceduto da backslash e non dentro '...' o "..."
    # Per i nostri casi basta controllare se finisce con '&' o ha ' & ' prima di ; | && ||
    cmd = comando.strip()
    if cmd.endswith('&'):
        return True
    # Controlla ' &' seguito da separatori di comando
    return bool(re.search(r'\s&\s*[;|&]', cmd))


def _ha_ciclo_attesa(comando: str) -> bool:
    """Vero se c'è while/until insieme a sleep (ciclo di attesa)."""
    return bool(re.search(r'\b(while|until)\b', comando)) and 'sleep' in comando


def decidi(nome_strumento: str, tool_input: dict):
    # ScheduleWakeup
    if nome_strumento == "ScheduleWakeup":
        delay = tool_input.get("delaySeconds")
        if isinstance(delay, (int, float)) and delay < 1200:
            return ("blocca", MESSAGGIO_BLOCCO)
        return None

    # CronCreate
    if nome_strumento == "CronCreate":
        cron = tool_input.get("cron", "")
        if not isinstance(cron, str) or not cron.strip():
            return None
        minuti = cron.split()[0] if cron.split() else ""
        if minuti == "*":
            return ("blocca", MESSAGGIO_BLOCCO)
        if minuti.startswith("*/"):
            try:
                n = int(minuti[2:])
                if n < 20:
                    return ("blocca", MESSAGGIO_BLOCCO)
            except ValueError:
                pass
        return None

    # Monitor
    if nome_strumento == "Monitor":
        timeout = tool_input.get("timeout_ms")
        if isinstance(timeout, (int, float)) and timeout < 1_200_000:
            return ("blocca", MESSAGGIO_BLOCCO)
        return None

    # Bash
    if nome_strumento == "Bash":
        comando = tool_input.get("command", "")
        if not isinstance(comando, str):
            return None

        # 1) Ciclo di attesa (while/until + sleep) con sleep < 1200 e non in background
        if _ha_ciclo_attesa(comando) and not _in_background(comando):
            for secondi, _ in _estrai_sleep(comando):
                if secondi < 1200:
                    return ("blocca", MESSAGGIO_BLOCCO)

        # 2) sleep lungo (> 60) in primo piano (non in background, non dentro ciclo)
        if not _in_background(comando):
            for secondi, _ in _estrai_sleep(comando):
                if secondi > 60:
                    # Se c'è anche while/until è già stato gestito sopra; qui blocchiamo sleep lungo standalone
                    if not _ha_ciclo_attesa(comando):
                        return ("blocca", MESSAGGIO_BLOCCO)

        # sleep breve (≤60) da solo è permesso
        return None

    return None


def da_evento(evento: dict):
    nome_strumento = evento.get("tool_name")
    tool_input = evento.get("tool_input", {})
    if not nome_strumento:
        return None
    return decidi(nome_strumento, tool_input)


if __name__ == "__main__":
    comune.esegui(da_evento)
