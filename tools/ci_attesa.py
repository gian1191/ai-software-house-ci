"""Aspetta i controlli di GitHub di un commit. Rosso blocca; tutto il resto lascia passare."""

from __future__ import annotations

import sys
import time

from tools import ci_verde


def aspetta_verde(commit: str, minuti: int = 20, ogni: int = 60, sconosciuto_max: int = 180,
                  stato=ci_verde.stato_ci, dorme=time.sleep) -> str:
    """Restituisce verde, rosso, in_corso o sconosciuto. Smette di aspettare allo scadere del tempo."""
    passati = 0
    senza_notizie = 0
    esito = stato(commit)
    while esito not in (ci_verde.VERDE, ci_verde.ROSSO):
        senza_notizie = senza_notizie + ogni if esito == ci_verde.SCONOSCIUTO else 0
        if passati >= minuti * 60 or senza_notizie > sconosciuto_max:
            break
        dorme(ogni)
        passati += ogni
        esito = stato(commit)
    return esito


if __name__ == "__main__":
    risultato = aspetta_verde(sys.argv[1])
    print(f"controlli GitHub: {risultato}")
    sys.exit(1 if risultato == ci_verde.ROSSO else 0)
