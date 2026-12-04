"""File che l'ordine vieta di toccare: se il Developer li ha modificati, lo script li rimette com'erano."""

from __future__ import annotations

import re
import subprocess

_DIVIETO = re.compile(r"non\s+(?:toccare|modificare)\s", re.IGNORECASE)
# da qui in poi la frase elenca ciò che si PUÒ cambiare: «Non modificare altri file: solo orchestrator.py»
_ECCEZIONE = re.compile(r"\b(?:solo|soltanto|tranne|eccetto|salvo|oltre|a parte|se non|altro che)\b", re.IGNORECASE)
_SEPARATORI = re.compile(r"[\s,;]+")
_CARATTERI = re.compile(r"[\w./-]+")
# il divieto finisce con la sua frase: punto, spazio e maiuscola
_FINE_FRASE = re.compile(r"\.\s+(?=[A-ZÀ-Ü«])")


def file_vietati(task: str) -> list[str]:
    """Percorsi citati dopo «Non toccare» / «Non modificare» nel testo dell'ordine (senza doppioni)."""
    trovati: list[str] = []
    frasi = [_ECCEZIONE.split(_FINE_FRASE.split(pezzo, 1)[0], 1)[0] for riga in task.split("\n") for pezzo in _DIVIETO.split(riga)[1:]]
    for frase in frasi:
        for parola in _SEPARATORI.split(frase):
            percorso = parola.strip(".")
            if "." not in percorso or not _CARATTERI.fullmatch(percorso):
                continue
            if percorso not in trovati:
                trovati.append(percorso)
    return trovati


def da_ripristinare(task: str, modificati: list[str]) -> list[str]:
    """Tra i file modificati dal Developer, quelli che l'ordine vietava di toccare."""
    vietati = set(file_vietati(task))
    return [p for p in modificati if p in vietati]


def ripristina(worktree, percorsi: list[str], base: str = "origin/main") -> list[str]:
    """Rimette ogni file com'era in `base` (git checkout); restituisce quelli ripristinati."""
    fatti: list[str] = []
    for percorso in percorsi:
        esito = subprocess.run(
            ["git", "checkout", base, "--", percorso],
            cwd=worktree, capture_output=True, text=True, check=False,
        )
        if esito.returncode == 0:
            fatti.append(percorso)
    return fatti


def modificati(worktree) -> list[str]:
    """File cambiati nel worktree rispetto all'ultimo commit (anche nuovi)."""
    esito = subprocess.run(["git", "status", "--porcelain"], cwd=worktree,
                           capture_output=True, text=True, check=False)
    return [riga[3:].strip() for riga in esito.stdout.splitlines() if len(riga) > 3]


def ripristina_vietati(worktree, task: str, base: str = "origin/main") -> list[str]:
    """Rimette da `base` i file modificati che l'ordine vieta di toccare; restituisce quelli rimessi."""
    da_rimettere = da_ripristinare(task, modificati(worktree))
    return ripristina(worktree, da_rimettere, base) if da_rimettere else []
