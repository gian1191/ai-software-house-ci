"""Ricrea la cartella di lavoro (worktree) di una sessione sparita, dal suo ramo se esiste."""

from __future__ import annotations

import subprocess
from pathlib import Path


def sana(cartella: Path, ramo: str, esegui) -> bool:
    """Git risponde nella cartella ed è sul ramo della sessione."""
    r = esegui(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cartella, capture_output=True, text=True)
    return r.returncode == 0 and (getattr(r, "stdout", "") or "").strip() == ramo


def ricrea(progetto: Path, cartella: Path, ramo: str, esegui=subprocess.run) -> str:
    """«presente», «ricreata», «ramo mancante» o «errore»."""
    def git(*args: str):
        return esegui(["git", *args], cwd=progetto, capture_output=True, text=True)

    if (cartella / ".git").exists():
        if sana(cartella, ramo, esegui):
            return "presente"
        # Il file .git c'è ma punta a un registro sparito (es. .git/worktrees cancellato) o, peggio, al
        # registro di un'altra sessione (nome riusato): la cartella è rotta o sul ramo sbagliato.
        # La metto da parte (senza cancellare niente) e la ricreo dal ramo.
        try:
            cartella.rename(cartella.with_name(cartella.name + ".rotta"))
        except OSError:
            return "errore"

    git("worktree", "prune")
    if git("rev-parse", "--verify", "--quiet", f"refs/heads/{ramo}").returncode == 0:
        comando = ["worktree", "add", str(cartella), ramo]  # senza -B: i commit già fatti restano
    elif git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{ramo}").returncode == 0:
        comando = ["worktree", "add", "-b", ramo, str(cartella), f"origin/{ramo}"]
    else:
        return "ramo mancante"
    return "ricreata" if git(*comando).returncode == 0 else "errore"


def frase(esito: str, nome: str) -> str:
    if esito == "ricreata":
        return f"Sessione {nome}: la cartella di lavoro era sparita, l'ho ricreata dal ramo e riparto da dove ero arrivato."
    if esito == "ramo mancante":
        return f"Sessione {nome}: la cartella di lavoro era sparita e non c'è nessun ramo da cui ricrearla, riparto da zero."
    if esito == "errore":
        return f"Sessione {nome}: non sono riuscito a ricreare la cartella di lavoro."
    return ""
