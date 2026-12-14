"""Pubblicazione: quando main si muove durante la suite, serve rifarla da capo?

Oggi `session_sync.sh land` rifà rebase, controlli e suite completa (circa 9 minuti) ogni volta che
main cambia mentre la suite gira. Se le PR entrate nel frattempo non toccano nessun file della PR
che si sta pubblicando, e nemmeno file condivisi da tutto il progetto, la suite già passata resta valida:
basta il rebase e il push.

    python -m tools.land_senza_rifare <base_provata> <nuova_base> <head>
    # esce con 0 se si può saltare la suite, con 1 se va rifatta,
    # con 2 se bastano le prove mirate dei file della PR e dei file nuovi di main (B13)

`base_provata` è il commit di main su cui la suite è passata, `nuova_base` è il main di adesso.
Nel dubbio (comando git che fallisce, nessun file letto) risponde 1: si rifà la suite.

B13: «file diversi» non basta. Una prova nuova di main (`tests/test_a.py`) può controllare `tools/a.py`
cambiato dalla PR, e un file nuovo di main può importare un modulo cambiato dalla PR. In quei casi
non si salta: ripartono le prove mirate (mai la suite intera sul Mac), i file del worktree si leggono dopo il rebase.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import PurePosixPath

from tools import percorso_sicuro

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
CARTELLA_PROVE = "tests/"
SENZA_NOME = ("__init__.py", "__main__.py")  # come parola, il nome della cartella lo dicono quasi tutte le prove
SALTA, RIFAI, SOLO_MIRATE = 0, 1, 2  # i codici di uscita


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


def _leggi_dal_disco(nome: str) -> str | None:
    """Il testo di un file del worktree (la cartella corrente); None se manca, è fuori o non si legge."""
    try:
        return percorso_sicuro.dentro(nome).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def _modulo(percorso: PurePosixPath) -> str:
    parti = list(percorso.with_suffix("").parts)
    if parti[-1] == "__init__":
        parti.pop()
    return ".".join(parti)


def _importati(testo: str) -> set[str] | None:
    """I moduli che un file Python importa (`from a import b` dà `a` e `a.b`); None se non si analizza."""
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return None
    nomi: set[str] = set()
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            prima = f"{nodo.module}." if nodo.module else ""
            if nodo.module:
                nomi.add(nodo.module)
            nomi.update(f"{prima}{a.name}" for a in nodo.names)
    return nomi


def _segni(file_pr: set[str]) -> tuple[set[str], re.Pattern | None]:
    """Come un altro file può parlare dei file della PR: i nomi da importare e le parole da nominare."""
    importabili: set[str] = set()
    parole: set[str] = set()
    for nome in file_pr:
        percorso = PurePosixPath(nome)
        if percorso.suffix == ".py":
            importabili.add(_modulo(percorso))
            if percorso.name not in SENZA_NOME:
                importabili.add(percorso.stem)  # `import a` o `from . import a`
                parole.add(percorso.stem)
        else:
            parole.add(percorso.name)
            if re.search(r"[_.-]", percorso.stem.strip(".")):
                parole.add(percorso.stem)
    trova = re.compile("|".join(rf"(?<!\w){re.escape(p)}(?!\w)" for p in sorted(parole))) if parole else None
    return importabili, trova


def legami(file_pr: set[str], file_nuovi_in_main: set[str],
           leggi: Callable[[str], str | None] | None = None) -> list[str]:
    """I file nuovi di main che parlano di un file della PR: una prova che lo importa o lo nomina,
    o un file Python che importa un suo modulo."""
    leggi = leggi or _leggi_dal_disco
    importabili, trova = _segni(file_pr)
    trovati = []
    for nome in sorted(file_nuovi_in_main):
        if not nome.endswith(".py"):
            continue
        testo = leggi(nome)
        if testo is None:
            continue
        importati = _importati(testo) or set()
        nomina = nome.startswith(CARTELLA_PROVE) and trova is not None and trova.search(testo)
        if importati & importabili or nomina:
            trovati.append(nome)
    return trovati


def scelta(file_pr: set[str], file_nuovi_in_main: set[str],
           leggi: Callable[[str], str | None] | None = None) -> int:
    """SALTA, RIFAI (suite e controlli da capo) o SOLO_MIRATE (B13: ripartono solo le prove mirate)."""
    if not file_pr or not file_nuovi_in_main or file_pr & file_nuovi_in_main:
        return RIFAI
    for nome in file_nuovi_in_main | file_pr:
        if nome in FILE_CONDIVISI or nome.startswith(CARTELLE_CONDIVISE):
            return RIFAI
    return SOLO_MIRATE if legami(file_pr, file_nuovi_in_main, leggi) else SALTA


def puo_saltare_suite(file_pr: set[str], file_nuovi_in_main: set[str],
                      leggi: Callable[[str], str | None] | None = None) -> bool:
    """Vero solo se i due gruppi di file non si sovrappongono, main non ha toccato file condivisi
    e nessun file nuovo di main parla di un file della PR."""
    return scelta(file_pr, file_nuovi_in_main, leggi) == SALTA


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
    print(f"file cambiati: {len(nuovi)}")  # B34: il land scrive il conto nel registro quando salta le prove
    esito = scelta(della_pr, nuovi)
    if esito == SALTA:
        print(f"main ha toccato {len(nuovi)} file, nessuno della PR: la suite già passata vale ancora")
    elif esito == SOLO_MIRATE:
        print("main ha file nuovi che parlano dei file della PR "
              f"({', '.join(legami(della_pr, nuovi))}): rilancio le prove mirate")
    else:
        print("main ha toccato file della PR o file condivisi: rifaccio la suite")
    return esito


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
