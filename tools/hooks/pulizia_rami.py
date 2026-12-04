#!/usr/bin/env python3
"""Hook Stop: ricorda i rami già uniti a main che si possono cancellare (solo avviso)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

IGNORATI = ("origin/main", "origin/master", "origin/HEAD")


def decidi(rami_uniti):
    rami = [r.replace("origin/", "", 1) for r in rami_uniti
            if r not in IGNORATI and not r.startswith("origin/ai-house/") and "->" not in r]
    if not rami:
        return None
    resto = "" if len(rami) <= 5 else ", ..."
    return ("avvisa", f"Rami già uniti da cancellare: {', '.join(rami[:5])}{resto}.")


def da_evento(evento):
    uscita = comune.git(evento.get("cwd"), "branch", "-r", "--merged", "origin/main")
    return decidi([r.strip() for r in uscita.splitlines()])


if __name__ == "__main__":
    comune.esegui(da_evento)
