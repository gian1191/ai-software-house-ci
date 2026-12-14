"""Pulizia automatica delle cartelle di sessione obsolete in runs/.

Questo modulo identifica e rimuove le cartelle delle sessioni finite il cui ramo
non esiste più, mantenendo sempre le ultime 10 sessioni e i file di cronaca
(stato-*.md, cartella_ordini/, log).

Toglie anche le scorte dei pacchetti (`<lavoro>.scorta-pacchetti`, ordine K64): quelle dentro una
sessione che se ne va, e quelle rimaste in una sessione che resta ma il cui lavoro è già stato tolto.
"""
import os
import subprocess
import shutil
import time
from pathlib import Path
from typing import List, Tuple, Set

import tools.pulizia_automatica as pa
from tools import scarico_pacchetti

SCORTA = ".scorta-pacchetti"


def cartelle_da_togliere(
    cartelle: List[Tuple[str, float]],
    rami_esistenti: Set[str],
    worktree_registrati: Set[str],
    tieni: int = 10,
    eta_minima_ore: float = 48.0,
) -> List[str]:
    """Restituisce la lista dei nomi delle cartelle da eliminare.

    Args:
        cartelle: Lista di tuple (nome, eta_ore) con nomi tipo "Ai-Software-House-20261116-135610".
        rami_esistenti: Insieme di rami locali e remoti senza prefisso "origin/".
        worktree_registrati: Insieme dei nomi di cartella dei worktree ancora registrati.
        tieni: Numero di cartelle più recenti da mantenere sempre (default 10).
        eta_minima_ore: Età minima in ore per considerare una cartella eliminabile (default 48).

    Returns:
        Lista dei nomi delle cartelle da eliminare.
    """
    # Filtra: scarta quelli che non iniziano con "Ai-Software-House-"
    prefisso = "Ai-Software-House-"
    candidate = [(nome, eta) for nome, eta in cartelle if nome.startswith(prefisso)]

    # Ordina per nome (che contiene timestamp) - l'ultimo è il più recente
    candidate.sort(key=lambda x: x[0])

    # Tieni sempre gli ultimi `tieni`
    if tieni > 0 and len(candidate) > tieni:
        da_valutare = candidate[:-tieni]
    elif tieni == 0:
        da_valutare = candidate
    else:
        return []

    da_togliere = []

    for nome, eta in da_valutare:
        # Controlla età
        if eta < eta_minima_ore:
            continue
        # Controlla se il ramo esiste (formato "ai-house/<nome>")
        ramo_corrispondente = f"ai-house/{nome}"
        if ramo_corrispondente in rami_esistenti:
            continue
        # Controlla se c'è un worktree registrato
        if nome in worktree_registrati:
            continue
        da_togliere.append(nome)

    return da_togliere


def _get_git_root(cwd: Path) -> Path:
    """Trova la radice del repository git (genitore di --git-common-dir)."""
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Impossibile trovare la radice git: {result.stderr.strip()}")
    git_common_dir = Path(result.stdout.strip())
    # La radice è il genitore di .git (o della worktree)
    return git_common_dir.parent


def _get_runs_folders(cwd: Path) -> List[Tuple[str, float]]:
    """Legge le cartelle in runs/ e restituisce (nome, età_in_ore)."""
    root = _get_git_root(cwd)
    runs_dir = root / "runs"
    if not runs_dir.is_dir():
        return []

    now = time.time()
    cartelle = []
    for entry in runs_dir.iterdir():
        if entry.is_dir():
            mtime = entry.stat().st_mtime
            eta_ore = (now - mtime) / 3600.0
            cartelle.append((entry.name, eta_ore))
    return cartelle


def _get_branches(cwd: Path) -> Set[str]:
    """Ottiene i rami locali e remoti (senza prefisso origin/)."""
    result = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes/origin"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return set()

    rami = set()
    for line in result.stdout.strip().splitlines():
        line = line.strip()
        if line.startswith("origin/"):
            line = line[len("origin/"):]
        rami.add(line)
    return rami


def _get_worktrees(cwd: Path) -> Set[str]:
    """Ottiene i nomi delle cartelle dei worktree registrati."""
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return set()

    worktrees = set()
    for line in result.stdout.strip().splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):].strip())
            worktrees.add(path.name)
    return worktrees


def piano_runs(cwd: Path) -> List[str]:
    """Calcola il piano di pulizia per runs/.

    Args:
        cwd: Directory di lavoro (qualsiasi percorso dentro il repo).

    Returns:
        Lista dei nomi delle cartelle da eliminare.
    """
    cartelle = _get_runs_folders(cwd)
    rami_esistenti = _get_branches(cwd)
    worktree_registrati = _get_worktrees(cwd)
    return cartelle_da_togliere(cartelle, rami_esistenti, worktree_registrati)


def _scorte_della_sessione(cartella: Path) -> List[Path]:
    """Le scorte dei pacchetti nella cartella di una sessione (mai dentro una cartella collegata)."""
    if cartella.is_symlink() or not cartella.is_dir():
        return []
    return sorted(voce for voce in cartella.iterdir() if voce.name.endswith(SCORTA) and voce.name != SCORTA)


def _lavoro_della_scorta(scorta: Path) -> Path:
    return scorta.with_name(scorta.name[: -len(SCORTA)])


def scorte_orfane(runs_dir: Path) -> List[Path]:
    """Le scorte dei pacchetti rimaste senza il loro lavoro: la casa ha già tolto la cartella di
    lavoro (sessione pulita o archiviata), ma la scorta accanto è rimasta lì a occupare spazio (K64)."""
    if not runs_dir.is_dir():
        return []
    return [scorta for sessione in sorted(runs_dir.iterdir()) for scorta in _scorte_della_sessione(sessione)
            if not os.path.lexists(_lavoro_della_scorta(scorta))]


def _butta_scorte(scorte: List[Path], perche: str, runs_dir: Path, scrivi, righe: List[str]) -> None:
    """Toglie le scorte con scarico_pacchetti.butta_scorta: un collegamento si toglie e basta, senza
    seguirlo."""
    for scorta in scorte:
        nome = scorta.relative_to(runs_dir)
        msg = f"Tolgo la scorta dei pacchetti runs/{nome} ({perche})."
        scrivi(msg)
        righe.append(msg)
        try:
            scarico_pacchetti.butta_scorta(_lavoro_della_scorta(scorta))
        except OSError as e:
            err_msg = f"Errore togliendo la scorta dei pacchetti runs/{nome}: {e}"
            scrivi(err_msg)
            righe.append(err_msg)


def esegui_runs(nomi: List[str], cwd: Path, scrivi=print) -> List[str]:
    """Esegue l'eliminazione delle cartelle specificate.

    Prima di ogni cartella toglie le sue scorte dei pacchetti, così non restano nemmeno se la cartella
    non si riesce a togliere; alla fine toglie le scorte rimaste senza il loro lavoro (K64).

    Args:
        nomi: Lista dei nomi delle cartelle da eliminare.
        cwd: Directory di lavoro.
        scrivi: Funzione per scrivere i messaggi (default print).

    Returns:
        Lista delle righe scritte (per registrazione).
    """
    root = _get_git_root(cwd)
    runs_dir = root / "runs"
    righe = []

    for nome in nomi:
        percorso = runs_dir / nome
        if not percorso.is_dir():
            msg = f"Cartella runs/{nome} non trovata, salto."
            scrivi(msg)
            righe.append(msg)
            continue

        msg = f"Tolgo la cartella runs/{nome}."
        scrivi(msg)
        righe.append(msg)
        _butta_scorte(_scorte_della_sessione(percorso), "la sessione se ne va", runs_dir, scrivi, righe)

        try:
            shutil.rmtree(percorso)
        except Exception as e:
            err_msg = f"Errore eliminando runs/{nome}: {e}"
            scrivi(err_msg)
            righe.append(err_msg)

    _butta_scorte(scorte_orfane(runs_dir), "il suo lavoro non c'è più", runs_dir, scrivi, righe)

    # Registra nel log
    if righe:
        pa.registra(cwd, righe)

    return righe
