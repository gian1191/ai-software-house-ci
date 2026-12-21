"""Rami locali ai/<tema> con lavoro pronto da pubblicare nel ramo base (sola lettura)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools.ramo_base import riferimento
from tools.ramo_in_main import contenuto_in_main


def _git(cwd, *argomenti) -> tuple[int, str]:
    r = subprocess.run(
        ["git", *argomenti], cwd=str(cwd), capture_output=True, text=True, timeout=60, check=False
    )
    return r.returncode, r.stdout.strip()


# G26: la stessa regola di `tema_ok` in tools/session_sync.sh. Un nome che comincia con «-» (ai/--help)
# il Revisore lo leggerebbe come un'istruzione invece che come il nome del lavoro.
TEMA_VALIDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def tema_da_ramo(ramo: str) -> str:
    """'ai/pr-207' -> 'pr-207'; un nome non valido (ai/--help) o un altro ramo (main, ai-house/...) -> ''."""
    if not ramo.startswith("ai/"):
        return ""
    tema = ramo[3:]
    return tema if TEMA_VALIDO.fullmatch(tema) else ""


def _rami_ai(radice) -> list[str]:
    _, uscita = _git(radice, "for-each-ref", "--format=%(refname:short)", "refs/heads/ai/")
    return [r.strip() for r in uscita.splitlines() if r.strip()]


def non_validi(radice) -> list[str]:
    """Rami locali ai/<nome> con un nome non valido: non vanno né al Revisore né a land (G26)."""
    return [ramo[3:] for ramo in _rami_ai(Path(radice)) if not tema_da_ramo(ramo)]


def pubblicabili(rami: list[dict]) -> list[str]:
    """Temi pronti: lavoro in più, cartella esistente, nessuna modifica non salvata, nessun conflitto."""
    return [
        r["tema"]
        for r in rami
        if r.get("tema")
        and r.get("commit", 0) > 0
        and r.get("cartella")
        and not r.get("modifiche", 0)
        and not r.get("conflitto")
    ]


def elenco(radice) -> list[dict]:
    """Descrive ogni ramo locale ai/<tema>: commit da pubblicare, modifiche, conflitto, cartella."""
    radice = Path(radice)
    base = riferimento()  # il ramo dove land pubblica oggi (origin/sviluppo), non origin/main fisso
    rami = []
    for ramo in _rami_ai(radice):
        tema = tema_da_ramo(ramo)
        if not tema:
            continue
        _, cherry = _git(radice, "cherry", base, ramo)
        commit = sum(1 for riga in cherry.splitlines() if riga.startswith("+"))
        if commit and contenuto_in_main(radice, ramo, base):
            commit = 0
        lavoro = radice / "work" / tema
        modifiche = 0
        if lavoro.is_dir():
            _, stato = _git(lavoro, "status", "--porcelain")
            modifiche = len(stato.splitlines())
        rc, _ = _git(radice, "merge-tree", "--write-tree", base, ramo)
        rami.append(
            {"tema": tema, "commit": commit, "modifiche": modifiche, "conflitto": rc != 0, "cartella": lavoro.is_dir()}
        )
    return rami


if __name__ == "__main__":
    scelti = non_validi(Path.cwd()) if sys.argv[1:] == ["--non-validi"] else pubblicabili(elenco(Path.cwd()))
    for tema in scelti:
        print(tema)
