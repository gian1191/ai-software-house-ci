"""Pubblicazione: quando main si muove durante la suite, serve rifarla da capo?

Oggi `session_sync.sh land` rifà rebase, controlli e suite completa (circa 9 minuti) ogni volta che
main cambia mentre la suite gira. Se le PR entrate nel frattempo non toccano nessun file della PR
che si sta pubblicando, e nemmeno file condivisi da tutto il progetto, la suite già passata resta valida:
basta il rebase e il push.

    python -m tools.land_senza_rifare <base_provata> <nuova_base> <head>
    # esce con 0 se si può saltare la suite, con 1 se va rifatta

`base_provata` è il commit di main su cui la suite è passata, `nuova_base` è il main di adesso.
Nel dubbio (comando git che fallisce, nessun file letto) risponde 1: si rifà la suite.
"""
from __future__ import annotations

import re
import subprocess
import sys

# Un cambio qui può rompere prove di file che non c'entrano: la suite si rifà sempre.
FILE_CONDIVISI = (
    "requirements.txt",
    "pyproject.toml",
    "tools/session_sync.sh",
    "tools/load_guard.py",
    "tools/land_checks.py",
    "tests/__init__.py",
)
CARTELLE_CONDIVISE = (".github/",)
SICURO = re.compile(r"^[\w./:@^~=,+-]{1,300}$")


def file_cambiati(da: str, a: str) -> set[str] | None:
    """File cambiati tra due commit; None se git non risponde o i nomi non sono sicuri."""
    if not (SICURO.match(da) and SICURO.match(a)):
        return None
    risultato = subprocess.run(
        ["git", "diff", "--name-only", f"{da}...{a}"], capture_output=True, text=True, check=False
    )
    if risultato.returncode != 0:
        return None
    return {riga for riga in risultato.stdout.splitlines() if riga}


def puo_saltare_suite(file_pr: set[str], file_nuovi_in_main: set[str]) -> bool:
    """Vero solo se i due gruppi di file non si sovrappongono e main non ha toccato file condivisi."""
    if not file_pr or not file_nuovi_in_main:
        return False
    if file_pr & file_nuovi_in_main:
        return False
    for nome in file_nuovi_in_main | file_pr:
        if nome in FILE_CONDIVISI or nome.startswith(CARTELLE_CONDIVISE):
            return False
    return True


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("uso: land_senza_rifare <base_provata> <nuova_base> <head>")
        return 1
    base_provata, nuova_base, head = argv
    nuovi = file_cambiati(base_provata, nuova_base)
    della_pr = file_cambiati(nuova_base, head)
    if nuovi is None or della_pr is None:
        print("non riesco a leggere i file cambiati: rifaccio la suite")
        return 1
    if puo_saltare_suite(della_pr, nuovi):
        print(f"main ha toccato {len(nuovi)} file, nessuno della PR: la suite già passata vale ancora")
        return 0
    print("main ha toccato file della PR o file condivisi: rifaccio la suite")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
