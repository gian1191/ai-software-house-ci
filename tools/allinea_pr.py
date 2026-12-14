"""Decisioni per allineare le PR aperte della casa (regola «Meno token sprecati»).

Non esegue nulla: dice cosa fare di ogni PR e quando fermarsi. Lo script
runs/cotti-ordini/allinea-pr.sh usa questo modulo e fa i comandi.
"""

from __future__ import annotations

import re
import subprocess
import sys

from tools import main_rosso as _main_rosso
from tools import riferimento_git

SALTA = {211}  # unione affidata a revisione-pr211.sh
_RAMO_CASA = re.compile(r"^ai-house/")


def da_trattare(prs: list[dict]) -> list[dict]:
    """PR della casa (ramo ai-house/*), senza quelle da saltare, dalla più vecchia."""
    scelte = [
        p for p in prs
        if _RAMO_CASA.match(p.get("headRefName", "")) and p.get("number") not in SALTA
    ]
    return sorted(scelte, key=lambda p: p["number"])


def conta_commit_nuovi(uscita: str, codice: int) -> int | None:
    """Quanti commit nuovi ha il ramo, dall'uscita di `git cherry` (righe «+»); None se git è fallito."""
    if codice != 0:
        return None
    return sum(1 for riga in uscita.splitlines() if riga.startswith("+"))


def conta_dal_ramo(base: str, ramo: str, cartella: str | None = None) -> int | None:
    """`git cherry origin/<base> origin/<ramo>` contato; None se il conto non si legge.

    None quando il nome è vuoto o strano (gh non ha risposto: caso vero PR 656 del 1/12),
    quando il ramo non esiste o git non risponde. Mai 0 per sbaglio: 0 vuol dire «chiudi»."""
    try:
        base, ramo = riferimento_git.sicuro(base), riferimento_git.sicuro(ramo)
    except ValueError:
        return None
    try:
        esito = subprocess.run(
            ["git", "cherry", f"origin/{base}", f"origin/{ramo}"],
            capture_output=True, text=True, timeout=120, check=False, cwd=cartella,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return conta_commit_nuovi(esito.stdout, esito.returncode)


def decidi(
    commit_nuovi: int | None, conflitto: bool, controlli_verdi: bool, main_rosso: bool | None = None
) -> tuple[str, str]:
    """Ritorna (azione, motivo): «chiudi», «unisci» o «lascia».

    Conto dei commit non letto (None): «lascia», mai «chiudi», così una richiesta viva
    non viene chiusa e il suo ramo non viene cancellato solo perché GitHub non ha risposto.
    Con la suite di main rossa non si unisce: il land fallirebbe per colpa di main e la PR
    consumerebbe i suoi 3 tentativi. «lascia» non conta tentativi: si riprova al giro dopo."""
    if commit_nuovi is None:
        return "lascia", "non riesco a leggere il ramo: riprovo al prossimo giro"
    if commit_nuovi == 0:
        return "chiudi", "il lavoro è già in main"
    if conflitto:
        return "lascia", "ha conflitti con main: decide Titolare"
    if not controlli_verdi:
        return "lascia", "test o Sonar non verdi"
    if _main_rosso.main_rosso() if main_rosso is None else main_rosso:
        return "lascia", "la suite di main è rossa: aspetto la correzione di main, nessun tentativo consumato"
    return "unisci", "pronta: controlli verdi, nessun conflitto"


def sonar_peggiorato(prima: str, dopo: str) -> bool:
    """Vero se il gate di main era verde («success») e ora non lo è più."""
    return prima == "success" and dopo != "success"


def main(argv: list[str] | None = None) -> int:
    """`python -m tools.allinea_pr conta <base> <ramo>`: stampa il numero di commit nuovi (uscita 0),
    oppure «None» se non si legge (uscita 1: chi chiama non deve chiudere niente)."""
    argomenti = sys.argv[1:] if argv is None else argv
    if len(argomenti) != 3 or argomenti[0] != "conta":
        print("uso: python -m tools.allinea_pr conta <ramo base> <ramo della richiesta>", file=sys.stderr)
        return 2
    nuovi = conta_dal_ramo(argomenti[1], argomenti[2])
    print("None" if nuovi is None else nuovi)
    return 1 if nuovi is None else 0


if __name__ == "__main__":
    sys.exit(main())
