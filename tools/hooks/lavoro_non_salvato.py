#!/usr/bin/env python3
"""Hook Stop: a fine turno non deve restare lavoro non salvato (commit)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


def decidi(righe_stato, gia_avvisato):
    if gia_avvisato or not righe_stato:
        return None
    nomi = [r[3:] for r in righe_stato[:3]]
    altri = "" if len(righe_stato) <= 3 else ", ..."
    return ("blocca", f"Ci sono {len(righe_stato)} file non salvati (es. {', '.join(nomi)}{altri}). "
            "Fai commit (e land) oppure dì all'utente che restano così, poi chiudi.")


def da_evento(evento):
    uscita = comune.git(evento.get("cwd"), "status", "--porcelain")
    return decidi(uscita.splitlines() if uscita else [], bool(evento.get("stop_hook_active")))


if __name__ == "__main__":
    comune.esegui(da_evento)
