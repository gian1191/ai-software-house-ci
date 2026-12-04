#!/usr/bin/env python3
"""Hook Stop: il flusso è sviluppo e test alla casa, review firmata, pubblicazione dalla casa.

A fine turno avvisa (senza bloccare né far restare in ascolto) se le unioni in main sono ferme:
- c'è runs/cotti-ordini/STOP-UNIONI.txt (un passo si è fermato e aspetta che qualcuno lo legga);
- il job launchd «unioni automatiche» non è installato mentre ci sono PR della casa aperte.
La review firmata (runs/revisioni/<tema>.ok) resta ciò che autorizza l'unione: qui non si crea mai.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

PLIST = os.path.expanduser("~/Library/LaunchAgents/com.ai-software-house.unioni-automatiche.plist")


def decidi(testo_stop, job_installato, pr_aperte, gia_avvisato):
    if gia_avvisato:
        return None
    if testo_stop:
        return ("avvisa", "Le unioni in main sono ferme: %s. Leggi runs/cotti-ordini/STOP-UNIONI.txt, "
                "risolvi e cancellalo; poi il job riparte da solo." % testo_stop.strip().splitlines()[0])
    if pr_aperte and not job_installato:
        return ("avvisa", "Ci sono PR della casa aperte ma il job delle unioni automatiche non è installato: "
                "lancia una volta «bash tools/unioni-automatiche-installa.sh» (la pubblicazione la fa la casa, "
                "dopo la revisione firmata).")
    return None


def _leggi(percorso):
    try:
        with open(percorso, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def da_evento(evento):
    if evento.get("hook_event_name") != "Stop":
        return None
    radice = os.environ.get("CLAUDE_PROJECT_DIR") or evento.get("cwd") or "."
    stop = _leggi(os.path.join(radice, "runs/cotti-ordini/STOP-UNIONI.txt"))
    rami = comune.git(radice, "branch", "-r", "--list", "origin/ai-house/*")
    return decidi(stop, os.path.exists(PLIST), bool(rami), bool(evento.get("stop_hook_active")))


if __name__ == "__main__":
    comune.esegui(da_evento)
