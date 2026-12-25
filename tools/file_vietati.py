"""File che l'ordine vieta di toccare: se il Developer li ha modificati, lo script li rimette com'erano."""

from __future__ import annotations

import re

from tools import workspace

_DIVIETO = re.compile(r"non\s+(?:toccare|modificare)(?=[\s:]|$)", re.IGNORECASE)
# da qui in poi la frase elenca ciò che si PUÒ cambiare: «Non modificare altri file: solo orchestrator.py»
_ECCEZIONE = re.compile(r"\b(?:solo|soltanto|tranne|eccetto|salvo|oltre|a parte|se non|altro che)\b", re.IGNORECASE)
_SEPARATORI = re.compile(r"[\s,;]+")
_CARATTERI = re.compile(r"[\w./-]+")
# il divieto finisce con la sua frase: punto, spazio e maiuscola
_FINE_FRASE = re.compile(r"\.\s+(?=[A-ZÀ-Ü«])")
# B99: apici, virgolette, parentesi e punteggiatura attorno al nome non contano («non toccare `tools/x.py`.»).
# Davanti il punto resta: è parte di nomi come .claude/settings.json.
_BORDI_DAVANTI = "`'\"«»()[]:,;"
_BORDI_DIETRO = _BORDI_DAVANTI + "."
# una riga di elenco: «- tools/x.py», «* tools/y.py», «• …», «1. …», «2) …»
_VOCE_ELENCO = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+")


def _frasi_vietate(task: str) -> list[str]:
    """Il pezzo di testo dopo ogni «Non toccare» / «Non modificare», fino alla fine della frase.

    Dopo «Non toccare:» a fine riga il divieto continua a capo: la riga dopo, o tutto l'elenco puntato che segue.
    """
    righe = task.split("\n")
    frasi: list[str] = []
    for i, riga in enumerate(righe):
        for pezzo in _DIVIETO.split(riga)[1:]:
            if not pezzo.strip(" \t:"):
                pezzo = " ".join(_elenco_sotto(righe[i + 1:]))
            frasi.append(_ECCEZIONE.split(_FINE_FRASE.split(pezzo, 1)[0], 1)[0])
    return frasi


def _elenco_sotto(righe: list[str]) -> list[str]:
    """Le righe subito sotto «Non toccare:»: una riga normale, oppure le voci puntate di fila."""
    if not righe or not righe[0].strip():
        return []
    if not _VOCE_ELENCO.match(righe[0]):
        return [righe[0]]
    voci = []
    for riga in righe:
        if not (voce := _VOCE_ELENCO.match(riga)):
            break
        voci.append(riga[voce.end():])
    return voci


def _percorso(parola: str) -> str | None:
    """Il nome di file o cartella dentro una parola, tolti i bordi; None se non sembra un percorso."""
    percorso = parola.lstrip(_BORDI_DAVANTI).rstrip(_BORDI_DIETRO)
    if not _CARATTERI.fullmatch(percorso) or not percorso.strip("./"):
        return None
    if percorso.endswith("/"):  # una cartella intera: «non toccare tools/hooks/»
        return percorso
    return percorso if "." in percorso else None


def file_vietati(task: str) -> list[str]:
    """Percorsi citati dopo «Non toccare» / «Non modificare» nel testo dell'ordine (senza doppioni).

    Un nome che finisce con «/» è una cartella: vale per tutto quello che c'è dentro.
    """
    trovati: list[str] = []
    for frase in _frasi_vietate(task):
        for parola in _SEPARATORI.split(frase):
            percorso = _percorso(parola)
            if percorso and percorso not in trovati:
                trovati.append(percorso)
    return trovati


def _vietato(percorso: str, vietati: set[str]) -> bool:
    """Il file è vietato da solo o perché sta in una cartella vietata."""
    return percorso in vietati or any(v.endswith("/") and percorso.startswith(v) for v in vietati)


def da_ripristinare(task: str, modificati: list[str]) -> list[str]:
    """Tra i file modificati dal Developer, quelli che l'ordine vietava di toccare."""
    vietati = set(file_vietati(task))
    return [p for p in modificati if _vietato(p, vietati)]


def ripristina(worktree, percorsi: list[str], base: str = "origin/main") -> list[str]:
    """Rimette ogni file com'era in `base` (git checkout); restituisce quelli ripristinati."""
    fatti: list[str] = []
    for percorso in percorsi:
        esito = workspace.lancia_git(worktree, "checkout", base, "--", percorso, text=True)
        if esito.returncode == 0:
            fatti.append(percorso)
    return fatti


def modificati(worktree) -> list[str]:
    """File cambiati nel worktree rispetto all'ultimo commit (anche nuovi).

    WorkspaceError se git non risponde: il silenzio non vuol dire «niente di cambiato»."""
    return [riga[3:].strip() for riga in workspace.git(worktree, "status", "--porcelain").splitlines() if len(riga) > 3]


def ripristina_vietati(worktree, task: str, base: str = "origin/main") -> list[str]:
    """Rimette da `base` i file modificati che l'ordine vieta di toccare; restituisce quelli rimessi."""
    if not file_vietati(task):
        return []  # nessun divieto: non serve chiedere niente a git
    da_rimettere = da_ripristinare(task, modificati(worktree))
    return ripristina(worktree, da_rimettere, base) if da_rimettere else []
