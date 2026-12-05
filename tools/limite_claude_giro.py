"""Un controllo della pausa per il limite di Claude, per un job esterno ogni 20 minuti.

Uso: python -m tools.limite_claude_giro [--esegui]
Pausa ancora valida: non fa nulla. Pausa scaduta: con --esegui la toglie e avvisa sul Mac. Nessun polling.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

from tools import limite_claude, notifica_mac as invio

RUNS = Path(__file__).resolve().parent.parent / "runs"


def notifica_mac(testo: str, esegui=subprocess.run) -> None:
    script = 'display notification ' + json.dumps(testo) + ' with title "Ai-Software-House"'
    try:
        invio.manda(["osascript", "-e", script], esegui, capture_output=True, text=True)
    except FileNotFoundError:
        pass


def giro(cartella_runs: Path, adesso: datetime, esegui: bool = False, notifica=notifica_mac) -> str:
    attiva, fine = limite_claude.pausa_attiva(cartella_runs, adesso)
    if attiva:
        return f"casa in pausa fino alle {fine:%H:%M}"
    if not (Path(cartella_runs) / limite_claude.NOME_FILE).exists():
        return "nessuna pausa"
    if not esegui:
        return "pausa scaduta: con --esegui la tolgo"
    limite_claude.togli_pausa(cartella_runs)
    notifica("Il limite di Claude è finito: la casa riparte.")
    return "casa riattivata"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esegui", action="store_true", help="toglie davvero la pausa scaduta")
    args = parser.parse_args(argv)
    print(giro(RUNS, datetime.now(), args.esegui))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
