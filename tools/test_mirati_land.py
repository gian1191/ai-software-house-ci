"""Test del land: solo le prove dei file cambiati rispetto al ramo base, mai la suite intera (la fa GitHub).

Uso: python -m tools.test_mirati_land origin/main   (dal worktree, dopo il rebase)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools import prove_senza_suite, test_mirati


def scelta(worktree: Path, base: str) -> prove_senza_suite.Scelta | None:
    """Le prove da lanciare, o None se basta la documentazione."""
    cambiati = test_mirati.file_cambiati(worktree, base)
    if all(c.endswith(".md") for c in cambiati):
        return None
    return prove_senza_suite.scegli(worktree, cambiati)


def main(argv: list[str]) -> int:
    base = argv[0] if argv else "origin/main"
    cartella = Path.cwd()
    scelte = scelta(cartella, base)
    if scelte is None:
        print("Solo documenti cambiati: nessun test da lanciare.")
        return 0
    for riga in scelte.righe():
        print(riga, flush=True)
    if scelte.bloccanti:
        return 1
    if not scelte.moduli:
        print("Nessuna prova da lanciare.")
        return 0
    cmd = [sys.executable, "-m", "unittest", *(f"tests.{m}" for m in scelte.moduli)]
    return subprocess.run(cmd, cwd=cartella, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
