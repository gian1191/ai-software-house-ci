#!/usr/bin/env python3
"""Hook PreToolUse (Bash): il server dell'ufficio non si riavvia né si ferma senza il sì di Titolare."""
import fnmatch
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = "Questo comando riavvia o ferma il server dell'ufficio: Titolare ha detto sì?"
SERVIZIO = re.compile(r"com\.ai-software-house\.office.*\b(bootout|bootstrap|kickstart|unload|load|stop|remove|disable)\b"
                      r"|\b(bootout|bootstrap|kickstart|unload|load|stop|remove|disable)\b.*com\.ai-software-house\.office")
SCRIPT = re.compile(r"office_service\.sh\s+(install|restart|stop|uninstall)\b")
TAILSCALE = re.compile(r"tailscale\s+serve\s+(reset|off)\b")
# O04c, i comandi di Linux. «installa» sul Mac spegne e riaccende l'ufficio: vale come un riavvio.
SERVIZI = re.compile(r"""servizi_installa\.sh["']?\s+["']?((installa|togli)\b|\$)""")
SYSTEMD = re.compile(r"systemctl\s+--user\s+(stop|restart|disable|mask)\b.*ai-software-house-office")
FERMA_LINUX = re.compile(r"(?<![\w-])(stop|restart|try-restart|condrestart|reload-or-restart|try-reload-or-restart|force-reload"
                         r"|disable|mask|kill|freeze)(?![\w-])")
UFFICIO_LINUX = re.compile(r"ai-software-house(-office|-?[*?\[{])")
# Il nome intero, o un nome lasciato a metà (`P=ai-software-house`): quando il resto lo mette una variabile si chiede.
FORSE_UFFICIO = re.compile(r"ai-software-house(-office|-?[*?\[{$]|(?![\w-]))")


def _prende_ufficio(parole):
    """True se fra le parole c'è l'ufficio, anche preso con un jolly qualunque (`*office*`, `ai-*`)."""
    if UFFICIO_LINUX.search(parole):
        return True
    return any(fnmatch.fnmatchcase("ai-software-house-office.service", nome)
               for nome in re.sub(r"[\"'\\]", "", parole).split() if re.search(r"[*?\[]", nome))


def _ferma_su_linux(testo):
    """Completa SYSTEMD: True se uno dei comandi del testo ferma o riavvia l'ufficio con le parole in qualunque ordine."""
    # Con una variabile o con xargs il nome e il verbo possono stare altrove: allora si cercano in tutto il testo.
    altrove = bool(FERMA_LINUX.search(testo) and FORSE_UFFICIO.search(testo))
    for pezzo in re.split(r"[;&|\n]", testo.replace(">&", " ").replace("&>", " ")):
        davanti, trovato, parole = pezzo.partition("systemctl")
        if not trovato:
            continue
        if altrove and ("$" in parole or "xargs" in davanti):
            return True
        if FERMA_LINUX.search(parole) and _prende_ufficio(parole):
            return True
    return False


def decidi(comando):
    comando = comando or ""
    if SERVIZIO.search(comando) or SCRIPT.search(comando) or TAILSCALE.search(comando):
        return ("chiedi", MOTIVO)
    testo = comando.replace("\\\n", " ")  # un comando spezzato su due righe è un comando solo
    if SERVIZI.search(testo) or SYSTEMD.search(testo) or _ferma_su_linux(testo):
        return ("chiedi", MOTIVO)
    return None


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento)
