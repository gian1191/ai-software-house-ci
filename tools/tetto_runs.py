"""Tetto di peso per runs/: se la cartella supera il tetto toglie il superfluo, dal più inutile al più utile.

Ordine: cache mypy; cestino sessioni dal più vecchio; cartella «worktree» delle sessioni finite (resta il loro
eventi/log) solo se non ci si perde niente: nessuna modifica non salvata e commit già su GitHub; archivio dal più
vecchio. Mai: le ultime sessioni, quelle non finite, gli ordini in fila; cestino e archivio mai con una sessione
protetta (PR aperta o lavoro non in main). Di base elimina; con --simula stampa soltanto.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from tools import pulizia_automatica, pulizia_cestino, workspace

TETTO_BYTE = 1024**3
TIENI_ULTIME = 5
PREFISSO = "Ai-Software-House-"

Voce = tuple[str, Path, int]


def peso(percorso: Path) -> int:
    """Somma dei byte dei file sotto il percorso (0 se non esiste; i link non si seguono)."""
    try:
        if percorso.is_symlink():
            return 0
        if percorso.is_file():
            return percorso.stat().st_size
    except OSError:
        return 0
    totale = 0
    for radice, _, files in os.walk(percorso):
        for nome in files:
            try:
                totale += os.lstat(os.path.join(radice, nome)).st_size
            except OSError:
                pass
    return totale


def peso_runs(runs: Path) -> int:
    try:
        return sum(peso(voce) for voce in runs.iterdir())
    except OSError:
        return 0


def _cartelle(percorso: Path) -> list[Path]:
    try:
        return sorted(p for p in percorso.iterdir() if p.is_dir() and not p.is_symlink())
    except OSError:
        return []


def voci(runs: Path, protetta: Callable[[str], bool], sicura: Callable[[Path], bool],
         ultime: int = TIENI_ULTIME) -> Iterator[Voce]:
    """Candidati nell'ordine in cui si rinuncia. Calcolati un po' alla volta: `protetta` e `sicura` possono essere lente."""
    mypy = runs / ".cache-controlli" / "mypy"
    if mypy.is_dir():
        yield "cache mypy (si rigenera)", mypy, peso(mypy)
    for giorno in _cartelle(runs / "cestino-sessioni"):
        if any(protetta(voce.name) for voce in _cartelle(giorno)):
            continue
        yield f"cestino sessioni {giorno.name}", giorno, peso(giorno)
    sessioni = [p for p in _cartelle(runs) if p.name.startswith(PREFISSO)]
    for sessione in sessioni[:-ultime] if ultime > 0 else sessioni:
        copia = sessione / "worktree"
        if not (sessione / "finished").exists() or not copia.is_dir() or not sicura(copia):
            continue
        yield f"copia del progetto nella sessione finita {sessione.name}", copia, peso(copia)
    for vecchia in _cartelle(runs / "archivio"):
        if not protetta(vecchia.name):
            yield f"archivio {vecchia.name}", vecchia, peso(vecchia)


def _git(cartella: Path, *args: str) -> subprocess.CompletedProcess:
    """Git con le difese della casa. Se non parte non solleva: ritorna un esito con errore."""
    try:
        return workspace.lancia_git(cartella, *args, text=True)
    except OSError as errore:
        return subprocess.CompletedProcess(args, 127, "", f"git non parte: {errore}")


def worktree_senza_perdite(copia: Path, cwd: Path) -> bool:
    """True se togliere la copia non perde niente: nessuna modifica non salvata e il commit è già su GitHub."""
    if not workspace.tutto_salvato(copia):
        return False
    punta = _git(copia, "rev-parse", "HEAD")
    if punta.returncode != 0 or not punta.stdout.strip():
        return False
    contenuto = _git(cwd, "branch", "-r", "--contains", punta.stdout.strip())
    return contenuto.returncode == 0 and bool(contenuto.stdout.strip())


def piano(runs: Path, protetta: Callable[[str], bool], sicura: Callable[[Path], bool], tetto: int = TETTO_BYTE) -> list[Voce]:
    """Cosa togliere per scendere sotto il tetto ([] se ci si è già)."""
    totale = peso_runs(runs)
    scelte: list[Voce] = []
    if totale <= tetto:
        return scelte
    for voce in voci(runs, protetta, sicura):
        scelte.append(voce)
        totale -= voce[2]
        if totale <= tetto:
            break
    return scelte


def _worktree_registrati(cwd: Path) -> set[Path]:
    risposta = _git(cwd, "worktree", "list", "--porcelain")
    if risposta.returncode != 0:
        return set()
    return {Path(r[len("worktree "):]).resolve() for r in risposta.stdout.splitlines() if r.startswith("worktree ")}


def _mb(byte: int) -> int:
    return round(byte / 1024 / 1024)


def esegui(scelte: list[Voce], cwd: Path) -> list[str]:
    """Toglie le voci: un worktree registrato con `git worktree remove`, il resto con rmtree. Poi `worktree prune`."""
    registrati = _worktree_registrati(cwd)
    righe: list[str] = []
    for motivo, percorso, byte in scelte:
        try:
            if percorso.resolve() in registrati:
                risposta = _git(cwd, "worktree", "remove", "--force", str(percorso))
                if risposta.returncode != 0:
                    raise OSError(risposta.stderr.strip() or "git worktree remove non riuscito")
            if percorso.exists():
                shutil.rmtree(percorso)
            righe.append(f"Tolgo {percorso.name} ({_mb(byte)} MB): {motivo}.")
        except OSError as errore:
            righe.append(f"Non ho potuto togliere {percorso.name} ({errore}).")
    _git(cwd, "worktree", "prune")
    return righe


def passo(cwd: Path, oggi: str = "", applica: bool = True, protetta: Callable[[str], bool] | None = None,
          tetto: int = TETTO_BYTE, sicura: Callable[[Path], bool] | None = None) -> list[str]:
    """Righe «Tolgo/Toglierei X (N MB): motivo.». Sotto il tetto: nessuna riga. Le righe vere vanno nel registro."""
    runs = cwd / "runs"
    if protetta is None:
        def protetta(nome: str) -> bool:
            return pulizia_cestino.sessione_protetta(nome, cwd)
    if sicura is None:
        def sicura(copia: Path) -> bool:
            return worktree_senza_perdite(copia, cwd)
    scelte = piano(runs, protetta, sicura, tetto)
    if not scelte:
        return []
    if not applica:
        return [f"Toglierei {p.name} ({_mb(b)} MB): {m}." for m, p, b in scelte]
    righe = esegui(scelte, cwd)
    pulizia_automatica.registra(cwd, righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tiene runs/ sotto il tetto di peso (1 GB)")
    parser.add_argument("--simula", action="store_true", help="Stampa soltanto, non cancella")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=not args.simula)
    print("\n".join(righe) if righe else "runs/ è sotto il tetto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
