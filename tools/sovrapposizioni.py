"""Avviso quando due lavori toccano lo stesso file: temi in work/ e PR aperte. Solo un avviso, non blocca mai.

    python -m tools.sovrapposizioni [--tema <tema>] [--base sviluppo] [--radice <cartella condivisa>]

Con --tema parla solo dei file di quel tema (lo usa «session_sync.sh land»), senza di tutti (lo usa «status»).
Un tema conta se il suo ultimo commit ha meno di tre giorni: le cartelle abbandonate farebbero solo rumore.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from tools import riferimento_git

GIORNI = 3
MASSIMO = 30
RAMI_FISSI = ("main", "sviluppo")  # la PR di promozione contiene tutto: non è un lavoro in corso


def _uscita(comando: list[str], cartella: Path, esegui) -> str:
    try:
        r = esegui(comando, cwd=str(cartella), capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def temi(radice: Path, base: str, esegui=subprocess.run, adesso: float | None = None) -> dict[str, tuple[str, set[str]]]:
    """{«tema x»: (ramo, file toccati)}: commit non ancora nella base e modifiche non salvate."""
    adesso = time.time() if adesso is None else adesso
    trovati = {}
    for cartella in sorted((radice / "work").glob("*")):
        if not (cartella / ".git").exists():
            continue
        quando = _uscita(["git", "log", "-1", "--format=%ct"], cartella, esegui).strip()
        if not quando.isdigit() or adesso - int(quando) > GIORNI * 86400:
            continue
        file = set(_uscita(["git", "diff", "--name-only", f"origin/{base}...HEAD"], cartella, esegui).splitlines())
        file |= set(_uscita(["git", "diff", "--name-only", "HEAD"], cartella, esegui).splitlines())
        file |= set(_uscita(["git", "ls-files", "--others", "--exclude-standard"], cartella, esegui).splitlines())
        if file:
            ramo = _uscita(["git", "rev-parse", "--abbrev-ref", "HEAD"], cartella, esegui).strip()
            trovati[f"tema {cartella.name}"] = (ramo, file)
    return trovati


def richieste(radice: Path, esegui=subprocess.run) -> dict[str, tuple[str, set[str]]] | None:
    """{«PR n»: (ramo, file)} delle PR aperte; None se GitHub non risponde."""
    testo = _uscita(["gh", "pr", "list", "--state", "open", "--limit", "50", "--json", "number,headRefName,files"],
                    radice, esegui)
    try:
        elenco = json.loads(testo)
        return {f"PR {p['number']}": (p["headRefName"], {f["path"] for f in p["files"]})
                for p in elenco if p["headRefName"] not in RAMI_FISSI}
    except (ValueError, KeyError, TypeError):
        return None


def avvisi(lavori: dict[str, tuple[str, set[str]]], tema: str | None = None) -> list[str]:
    mio = f"tema {tema}" if tema else None
    if mio and mio not in lavori:
        return []
    chi: dict[str, list[str]] = {}
    for nome, (ramo, file) in lavori.items():
        if mio and nome != mio and ramo == lavori[mio][0]:
            continue  # la PR del tema stesso
        for percorso in file:
            chi.setdefault(percorso, []).append(nome)
    righe = []
    for percorso, nomi in sorted(chi.items()):
        if len(nomi) < 2 or (mio and mio not in nomi):
            continue
        primo = mio or nomi[0]
        altri = ", ".join(n for n in nomi if n != primo)
        righe.append(f"attenzione: {percorso} " + ("" if mio else f"({primo}) ") + f"lo tocca anche {altri}")
    return righe


def main(argv: list[str], esegui=subprocess.run) -> int:
    parser = argparse.ArgumentParser(prog="sovrapposizioni")
    parser.add_argument("--tema")
    parser.add_argument("--base", default="sviluppo")
    parser.add_argument("--radice", default=".")
    scelte = parser.parse_args(argv)
    radice, base = Path(scelte.radice).resolve(), riferimento_git.sicuro(scelte.base)
    _uscita(["git", "fetch", "--quiet", "origin", base], radice, esegui)
    aperte = richieste(radice, esegui)
    if aperte is None:
        print("Sovrapposizioni: GitHub non risponde, guardo solo i temi.")
    righe = avvisi({**temi(radice, base, esegui), **(aperte or {})}, scelte.tema)
    for riga in righe[:MASSIMO]:
        print(riga)
    if len(righe) > MASSIMO:
        print(f"attenzione: altri {len(righe) - MASSIMO} file in comune non elencati")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
