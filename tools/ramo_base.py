"""Il ramo dove la casa pubblica: main oggi, sviluppo dopo il passaggio. Unico punto da cambiare (variabile RAMO_BASE)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

# K61: l'elenco unico dei rami che nessuna pulizia e nessun gancio deve cancellare (tools/hooks/main_protetto.py
# lo legge da qui; la sua copia di scorta deve restare uguale: lo controlla tests/test_rete_rami_protetti.py).
# G70: «cervello» è il ramo dei dati del secondo cervello (tools/ramo_cervello.py): non si cancella mai.
PROTETTI = ("main", "master", "HEAD", "sviluppo", "cartella-condivisa", "cervello")
_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_-]*$")


def file_interruttore(cartella: str | None = None) -> Path | None:
    """runs/ramo-base.txt nel checkout condiviso: l'interruttore unico (scrivi «sviluppo» per passare, «main» o cancella il file per tornare)."""
    risposta = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              cwd=cartella or Path(__file__).resolve().parent, capture_output=True, text=True, check=False)
    if risposta.returncode != 0 or not risposta.stdout.strip():
        return None
    return Path(risposta.stdout.strip()).parent / "runs" / "ramo-base.txt"


def _da_file(cartella: str | None = None) -> str:
    if "unittest" in sys.modules:  # le prove non leggono l'interruttore reale: restano ermetiche (usano RAMO_BASE o main)
        return ""
    percorso = file_interruttore(cartella)
    try:
        return percorso.read_text(encoding="utf-8").strip() if percorso else ""
    except OSError:
        return ""


def ramo_base() -> str:
    """Nome del ramo di pubblicazione: RAMO_BASE dall'ambiente, poi runs/ramo-base.txt, altrimenti main."""
    nome = os.environ.get("RAMO_BASE", "").strip() or _da_file() or "main"
    if not _VALIDO.match(nome):
        raise ValueError(f"RAMO_BASE non valido: {nome!r}")
    return nome


def riferimento() -> str:
    """Il ramo base come riferimento remoto, per esempio «origin/main»."""
    return f"origin/{ramo_base()}"


def ramo_di_sviluppo(progetto) -> str | None:
    """Il ramo di sviluppo del progetto (sviluppo, develop, ...) se esiste su origin, altrimenti None."""
    if not progetto:
        return None
    from tools import project_config
    r = subprocess.run(["git", "branch", "-r", "--format=%(refname:short)"], cwd=str(progetto),
                       capture_output=True, text=True, check=False)
    remoti = {riga.strip().removeprefix("origin/") for riga in r.stdout.splitlines()} if r.returncode == 0 else set()
    return next((nome for nome in project_config.DEV_BRANCHES if nome in remoti), None)


def scelto(predefinito: str | None, progetto=None) -> str | None:
    """Il ramo da cui parte la casa in un progetto: RAMO_BASE se è impostato; altrimenti il ramo di sviluppo
    del progetto se esiste su origin; altrimenti il ramo della configurazione (di solito main).
    Non dipende da runs/ramo-base.txt: ogni progetto decide in base ai propri rami."""
    nome = os.environ.get("RAMO_BASE", "").strip()
    if nome:
        if not _VALIDO.match(nome):
            raise ValueError(f"RAMO_BASE non valido: {nome!r}")
        return nome
    return ramo_di_sviluppo(progetto) or predefinito
