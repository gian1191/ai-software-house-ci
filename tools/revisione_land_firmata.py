"""La revisione firmata del Revisore, guardata prima di ogni `session_sync.sh land <tema>`.

La usano tutti e due i controlli, con la stessa frase: il guardiano di Claude (tools/hooks/revisione_land.py), che
legge il testo del comando, e il land stesso (B32), che la chiede da riga di comando prima del rebase:

    python -m tools.revisione_land_firmata <radice> <tema> <riferimento>

Commit e diff si leggono sempre in <radice>/work/<tema>, mai nella cartella da cui parte il comando. Stampa
«REVISIONE FIRMATA VALIDA» ed esce con 0 solo se la revisione è firmata, approvata e fatta su quel commit; ogni
altro caso, errori compresi, è un no.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Tuple

from tools import revisione_firma

# Anche con il percorso o la parola `land` tra virgolette: `"tools/session_sync.sh" 'land' t`.
LAND = re.compile(r"""session_sync\.sh["']?\s+["']?land["']?(?![\w.-])""")
# Il nome del lavoro dopo `land`: testo semplice, anche tra virgolette semplici o doppie, poi fine del comando.
NOME = re.compile(r"""\s+(?:"([A-Za-z0-9][A-Za-z0-9._-]*)"|'([A-Za-z0-9][A-Za-z0-9._-]*)'|([A-Za-z0-9][A-Za-z0-9._-]*))"""
                  r"""(?=$|[\s;&|)])""")
NOME_ILLEGGIBILE = ("Non riesco a leggere il nome del lavoro dopo 'session_sync.sh land': scrivi il nome del lavoro "
                    "per esteso, senza variabili.")
TEMA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
RIFERIMENTO = re.compile(r"[A-Za-z0-9][A-Za-z0-9/._-]*")
VALIDA = "REVISIONE FIRMATA VALIDA"

Misura = Callable[[str], Tuple[str, str]]


def frase(tema: str, motivo: str) -> str:
    """La frase del no, uguale per il guardiano e per il land."""
    return f"Revisione firmata non valida per '{tema}': {motivo}. Rilancia il Revisore."


def temi_del_land(comando: str) -> list[str | None]:
    """I nomi dei lavori di ogni `session_sync.sh land` nel comando; None dove il nome non si legge (variabile, $(…), niente)."""
    temi: list[str | None] = []
    for trovato in LAND.finditer(comando or ""):
        nome = NOME.match(comando, trovato.end())
        temi.append(next(g for g in nome.groups() if g) if nome else None)
    return temi


def _git(cartella: Path, *argomenti: str) -> str:
    r = subprocess.run(["git", "-C", str(cartella), *argomenti], capture_output=True, text=True, timeout=120,
                       check=False)
    if r.returncode != 0:
        raise RuntimeError(f"git {argomenti[0]} non riuscito in {cartella}")
    return r.stdout


def misura(radice: str, riferimento: str) -> Misura:
    """Per un tema: commit e impronta del diff di <radice>/work/<tema>, calcolati come li firma il Revisore
    (tools/revisore.py diff_del_ramo: `git diff <riferimento>...<commit>`, uscita intera)."""
    def del_tema(tema: str) -> tuple[str, str]:
        cartella = Path(radice) / "work" / tema
        cima = _git(cartella, "rev-parse", "--show-toplevel").strip()
        if os.path.realpath(cima) != os.path.realpath(cartella):  # cartella semplice: git leggerebbe il progetto sopra
            raise RuntimeError(f"{cartella} non è la cartella di lavoro di '{tema}'")
        commit = _git(cartella, "rev-parse", "HEAD").strip()
        return commit, revisione_firma.impronta(_git(cartella, "diff", f"{riferimento}...HEAD"))
    return del_tema


def chiave() -> bytes | None:
    """La chiave del Revisore; None anche se c'è ma non si legge (nel dubbio è un no)."""
    try:
        return revisione_firma.leggi_chiave()
    except (OSError, ValueError):
        return None


def verifica_tema(radice: str, tema: str, misura_tema: Misura, chiave_revisore: bytes | None) -> tuple[bool, str]:
    """(True, "") se la revisione di `tema` è valida per il commit e il diff del suo lavoro, altrimenti (False, motivo)."""
    try:
        commit, impronta_diff = misura_tema(tema)
    except Exception:  # qualunque errore nel leggere il lavoro è un no
        return (False, f"non riesco a leggere il lavoro in work/{tema}")
    return revisione_firma.verifica(radice, tema, commit, impronta_diff, chiave_revisore)


def controlla(comando: str, radice: str, misura_tema: Misura, chiave_revisore: bytes | None):
    """
    Controlla se ogni 'land' del comando ha una revisione firmata valida.

    Args:
        comando: La riga di comando da controllare.
        radice: La radice del repository (dove stanno runs/revisioni e work/<tema>).
        misura_tema: Dato un tema, restituisce (commit, impronta del diff) del suo lavoro (vedi `misura`).
        chiave_revisore: La chiave di firma del Revisore (bytes) o None.

    Returns:
        None se il comando non è un 'land' o se ogni revisione è valida.
        Una tupla ("blocca", messaggio) se una revisione non è valida o il nome del lavoro non si legge.
    """
    for tema in temi_del_land(comando):
        if tema is None:  # nel dubbio si blocca: il land partirebbe senza che si sappia quale revisione guardare
            return ("blocca", NOME_ILLEGGIBILE)
        ok, motivo = verifica_tema(radice, tema, misura_tema, chiave_revisore)
        if not ok:
            return ("blocca", frase(tema, motivo))
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not TEMA.fullmatch(argv[1]) or not RIFERIMENTO.fullmatch(argv[2]):
        print("uso: python -m tools.revisione_land_firmata <radice> <tema> <riferimento>")
        return 2
    radice, tema, riferimento = argv
    ok, motivo = verifica_tema(radice, tema, misura(radice, riferimento), chiave())
    print(VALIDA if ok else frase(tema, motivo))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
