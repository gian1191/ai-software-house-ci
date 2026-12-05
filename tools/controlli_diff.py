"""I controlli della pubblicazione, fatti dalla casa PRIMA di approvare un lavoro.

Sono gli stessi che `tools/session_sync.sh land` fa sul diff (CHECK_CMD): la casa non approva ciò che poi
verrebbe rifiutato. `land_checks` la casa lo lancia già prima dei test; qui ci sono tutti gli altri.
La prova di regola tests/test_regola_approvato_pubblicabile.py impone che i due elenchi restino uguali.

Uso: python -m tools.controlli_diff <commit o ramo di partenza>   (dal worktree)
"""
from __future__ import annotations

import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from tools import riferimento_git

GIA_DELLA_CASA = ("land_checks",)
PASSI: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("non_rompere", ()),
    ("copertura_js", ()),
    ("copertura_shell", ("--controlla",)),
    ("sonar_copertura", ("righe",)),
)


def comando(worktree: Path, base: str, python: str = sys.executable) -> str | None:
    """Il comando per la casa; None se il progetto non è la casa (non ha questi controlli)."""
    if not all((worktree / "tools" / nome).is_file() for nome in ("session_sync.sh", "controlli_diff.py")):
        return None
    # il posto «suite» lo tiene già chi lancia questo comando: senza LOAD_GUARD_OFF aspetterebbe sé stesso
    return f"LOAD_GUARD_OFF=1 {shlex.quote(python)} -m tools.controlli_diff {shlex.quote(base)}"


def motivo(worktree: Path, base: str, lancia: Callable[[Path, str, int], dict], limite: int) -> str | None:
    """None se la pubblicazione accetterebbe il lavoro, altrimenti cosa correggere."""
    da_lanciare = comando(worktree, base)
    if da_lanciare is None:
        return None
    esito = lancia(worktree, da_lanciare, limite)
    if esito["passed"]:
        return None
    return ("La pubblicazione rifiuterebbe questo lavoro, quindi non si può approvare. Correggi (di solito "
            "mancano prove per le righe nuove):\n" + str(esito.get("output", "")))


def main(argv: list[str], esegui=subprocess.run) -> int:
    if len(argv) != 1:
        print("Uso: python -m tools.controlli_diff <base>")
        return 2
    base = riferimento_git.sicuro(argv[0])
    for modulo, prima in PASSI:
        if esegui([sys.executable, "-m", f"tools.{modulo}", *prima, base], check=False).returncode != 0:
            print(f"Controllo di pubblicazione non superato: {modulo}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
