#!/usr/bin/env python3
"""Hook PreToolUse (Bash): il server dell'ufficio non si riavvia né si ferma senza il sì di Gianluca."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = "Questo comando riavvia o ferma il server dell'ufficio: Gianluca ha detto sì?"
SERVIZIO = re.compile(r"com\.ai-software-house\.office.*\b(bootout|bootstrap|kickstart|unload|load|stop|remove|disable)\b"
                      r"|\b(bootout|bootstrap|kickstart|unload|load|stop|remove|disable)\b.*com\.ai-software-house\.office")
SCRIPT = re.compile(r"office_service\.sh\s+(install|restart|stop|uninstall)\b")
TAILSCALE = re.compile(r"tailscale\s+serve\s+(reset|off)\b")


def decidi(comando):
    comando = comando or ""
    if SERVIZIO.search(comando) or SCRIPT.search(comando) or TAILSCALE.search(comando):
        return ("chiedi", MOTIVO)
    return None


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento)
