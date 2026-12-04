"""Prove di regola: i controlli rapidi su tutto il repository, da lanciare sempre prima di pubblicare e promuovere.

Una prova lo è se ha la riga `# prova-di-regola`. Uso: python -m tools.prove_di_regola   (dal worktree)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MARCA = "# prova-di-regola"


def moduli(worktree: Path, cartella: str = "tests") -> list[str]:
    """Nomi dei moduli di prova marcati, in ordine."""
    return [p.stem for p in sorted((worktree / cartella).glob("test_*.py"))
            if MARCA in p.read_text(encoding="utf-8", errors="replace").splitlines()]


def main() -> int:
    cartella = Path.cwd()
    trovati = [f"tests.{m}" for m in moduli(cartella)]
    if not trovati:
        print("Nessuna prova di regola.")
        return 0
    print("Prove di regola:", " ".join(trovati))
    return subprocess.run([sys.executable, "-m", "unittest", *trovati], cwd=cartella, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
