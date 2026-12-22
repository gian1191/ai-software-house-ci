"""G63: prepara, in una casa finta con git vero, un lavoro della casa come lo prepara la casa.

La casa mette il suo lavoro su un ramo `ai-house/…` di origin; per pubblicarlo crea `work/pr-<N>` (ramo `ai/pr-<N>`)
e ci porta tutto quel ramo in un salvataggio solo, «Unione PR <N> (ai-house/…)». Il giro dei rami locali prende solo
i rami fatti così, quindi le prove del giro usano questo attrezzo.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path


def ramo_della_casa(git: Callable[..., str], casa: Path, numero: int, file: str, testo: str, base: str) -> str:
    """Il ramo `ai-house/…` con il lavoro, solo su origin; restituisce il suo nome."""
    ramo = f"ai-house/prova-{numero}"
    cartella = casa / "work" / f"casa-{numero}"
    git(casa, "worktree", "add", "-q", "-b", ramo, str(cartella), base)
    (cartella / file).parent.mkdir(parents=True, exist_ok=True)
    (cartella / file).write_text(testo, encoding="utf-8")
    git(cartella, "add", "-A")
    git(cartella, "commit", "-q", "-m", "lavoro della casa")
    git(cartella, "push", "-q", "origin", ramo)
    git(casa, "worktree", "remove", "--force", str(cartella))
    git(casa, "branch", "-q", "-D", ramo)
    return ramo


def unisci(git: Callable[..., str], cartella: Path, numero: int, ramo: str) -> None:
    """Il salvataggio unico della casa in `work/pr-<N>`."""
    git(cartella, "merge", "-q", "--squash", f"origin/{ramo}")
    git(cartella, "commit", "-q", "-m", f"Unione PR {numero} ({ramo})")


def prepara(git: Callable[..., str], casa: Path, numero: int, file: str, testo: str, base: str = "sviluppo") -> Path:
    """Tutto il giro della casa: ramo `ai-house/…`, poi `work/pr-<N>` pronto; restituisce la cartella."""
    ramo = ramo_della_casa(git, casa, numero, file, testo, base)
    cartella = casa / "work" / f"pr-{numero}"
    git(casa, "worktree", "add", "-q", "-b", f"ai/pr-{numero}", str(cartella), base)
    unisci(git, cartella, numero, ramo)
    return cartella
