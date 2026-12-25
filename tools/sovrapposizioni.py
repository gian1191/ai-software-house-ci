"""Avviso quando due lavori toccano lo stesso file: temi in work/ e PR aperte. Solo un avviso, non blocca mai.
Dice anche il thread di chi tocca gli stessi file (dal registro runs/temi) e cosa fare.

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

from tools import registro_temi, riferimento_git, workspace

GIORNI = 3
MASSIMO = 30
RAMI_FISSI = ("main", "sviluppo")  # la PR di promozione contiene tutto: non è un lavoro in corso


def _git(cartella: Path, *argomenti: str) -> str:
    """L'uscita di git; vuota se git non riesce."""
    try:
        r = workspace.lancia_git(cartella, *argomenti, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError, workspace.WorkspaceError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def temi(radice: Path, base: str, adesso: float | None = None) -> dict[str, tuple[str, set[str]]]:
    """{«tema x»: (ramo, file toccati)}: commit non ancora nella base e modifiche non salvate."""
    adesso = time.time() if adesso is None else adesso
    trovati = {}
    for cartella in sorted((radice / "work").glob("*")):
        if not (cartella / ".git").exists():
            continue
        quando = _git(cartella, "log", "-1", "--format=%ct").strip()
        if not quando.isdigit() or adesso - int(quando) > GIORNI * 86400:
            continue
        file = set(_git(cartella, "diff", "--name-only", f"origin/{base}...HEAD").splitlines())
        file |= set(_git(cartella, "diff", "--name-only", "HEAD").splitlines())
        file |= set(_git(cartella, "ls-files", "--others", "--exclude-standard").splitlines())
        if file:
            ramo = _git(cartella, "rev-parse", "--abbrev-ref", "HEAD").strip()
            trovati[f"tema {cartella.name}"] = (ramo, file)
    return trovati


def richieste(radice: Path, esegui=subprocess.run) -> dict[str, tuple[str, set[str]]] | None:
    """{«PR n»: (ramo, file)} delle PR aperte; None se GitHub non risponde."""
    comando = ["gh", "pr", "list", "--state", "open", "--limit", "50", "--json", "number,headRefName,files"]
    try:
        r = esegui(comando, cwd=str(radice), capture_output=True, text=True, timeout=60, check=False)
        elenco = json.loads(r.stdout if r.returncode == 0 else "")
        return {f"PR {p['number']}": (p["headRefName"], {f["path"] for f in p["files"]})
                for p in elenco if p["headRefName"] not in RAMI_FISSI}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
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


def con_dichiarati(lavori: dict[str, tuple[str, set[str]]], dichiarati: dict[str, set[str]]) -> dict[str, tuple[str, set[str]]]:
    """Aggiunge i file che un tema ha dichiarato all'avvio (runs/temi): così il conflitto si vede prima di toccarli."""
    unito = dict(lavori)
    for tema, file in dichiarati.items():
        nome = f"tema {tema}"
        ramo, gia = unito.get(nome, (f"ai/{tema}", set()))
        unito[nome] = (ramo, gia | file)
    return unito


def con_nomi(righe: list[str], radice: Path) -> list[str]:
    """«tema x» diventa «tema x (thread «Titolo»)» quando il thread è in registro."""
    chiari = []
    for riga in righe:
        for tema in sorted(set(_temi_citati(riga))):
            riga = riga.replace(f"tema {tema}", registro_temi.chi(tema, radice))
        chiari.append(riga)
    return chiari


def _temi_citati(riga: str) -> list[str]:
    parole = riga.replace(",", " ").split()
    return [parole[i + 1] for i, p in enumerate(parole[:-1]) if p == "tema"]


ISTRUZIONE = ("Cosa fare: chi ha cominciato prima pubblica per primo. Tu aspetta il suo land e poi rifai "
              "'git rebase origin/<base>'; oppure sposta le tue modifiche in file nuovi per non toccare gli stessi.")


def main(argv: list[str], esegui=subprocess.run) -> int:
    parser = argparse.ArgumentParser(prog="sovrapposizioni")
    parser.add_argument("--tema")
    parser.add_argument("--base", default="sviluppo")
    parser.add_argument("--radice", default=".")
    scelte = parser.parse_args(argv)
    radice, base = Path(scelte.radice).resolve(), riferimento_git.sicuro(scelte.base)
    _git(radice, "fetch", "--quiet", "origin", base)
    aperte = richieste(radice, esegui)
    if aperte is None:
        print("Sovrapposizioni: GitHub non risponde, guardo solo i temi.")
    lavori = con_dichiarati({**temi(radice, base), **(aperte or {})}, registro_temi.dichiarati(radice))
    righe = con_nomi(avvisi(lavori, scelte.tema), radice)
    for riga in righe[:MASSIMO]:
        print(riga)
    if len(righe) > MASSIMO:
        print(f"attenzione: altri {len(righe) - MASSIMO} file in comune non elencati")
    if righe:
        print(ISTRUZIONE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
