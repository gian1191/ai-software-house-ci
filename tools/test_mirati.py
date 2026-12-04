"""Test mirati: dal secondo ciclo si rilanciano solo i test dei file toccati.

La suite intera (circa 9 minuti) gira al primo ciclo e una sola volta alla fine, prima
dell'approvazione. Nei cicli in mezzo, se ogni file cambiato ha almeno un test che lo
nomina, si lancia solo quello. Nel dubbio (comando non riconosciuto, file senza test,
troppi test) il comando resta quello intero.
"""
from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path

from tools import prove_di_regola

MAX_MODULI = 60  # oltre, tanto vale la suite intera
DISCOVER_RE = re.compile(r"^(?P<prefisso>.*?)-m\s+unittest\s+discover\b(?P<resto>.*)$")
CARTELLA_RE = re.compile(r"(?:-s|--start-directory)\s+(\S+)")
RIFERIMENTO_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./~^@-]*$")  # sha o ramo: mai un'opzione (-x)


def file_cambiati(worktree: Path, da_sha: str) -> list[str]:
    if not RIFERIMENTO_RE.match(da_sha):  # consiglio Sonar S8705: valida prima di passarlo a git
        raise ValueError(f"riferimento git non valido: {da_sha!r}")
    out = subprocess.run(["git", "diff", "--name-only", "--no-renames", da_sha, "HEAD", "--"], cwd=worktree,
                         capture_output=True, text=True, check=False)
    return [r for r in out.stdout.splitlines() if r]


def moduli_di_test(worktree: Path, cartella: str, cambiati: list[str]) -> list[str] | None:
    """Moduli di test da lanciare per i file cambiati, o None se non si può dire (suite intera)."""
    base = worktree / cartella
    tutti = sorted(base.glob("test_*.py"))
    scelti: set[str] = set()
    for percorso in cambiati:
        if percorso.endswith(".md"):
            continue
        p = Path(percorso)
        if p.suffix != ".py":
            return None
        if p.parent.as_posix() == cartella and p.name.startswith("test_"):
            if (worktree / percorso).is_file():
                scelti.add(p.stem)
            continue
        parola = re.compile(rf"\b{re.escape(p.stem)}\b")
        trovati = [t.stem for t in tutti if parola.search(t.read_text(errors="replace"))]
        if not trovati:
            return None
        scelti.update(trovati)
    if not scelti or len(scelti) > MAX_MODULI:
        return None
    return sorted(scelti.union(prove_di_regola.moduli(worktree, cartella)))  # i controlli di regola sempre


def comando_mirato(command: str | None, worktree: Path, da_sha: str | None) -> str | None:
    """`python -m unittest tests.test_a tests.test_b` per i file cambiati da `da_sha`, o None."""
    if not command or not da_sha or not RIFERIMENTO_RE.match(da_sha):
        return None
    m = DISCOVER_RE.match(command.strip())
    if not m:
        return None
    match = CARTELLA_RE.search(m["resto"])
    cartella = match[1] if match else "tests"
    cambiati = file_cambiati(worktree, da_sha)
    moduli = moduli_di_test(worktree, cartella, cambiati)
    if not moduli:
        return None
    pacchetto = cartella.strip("/").replace("/", ".")
    return f"{m['prefisso']}-m unittest " + " ".join(shlex.quote(f"{pacchetto}.{n}") for n in moduli)
