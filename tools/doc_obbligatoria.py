"""Documentazione obbligatoria: se cambia il codice devono cambiare anche i documenti (tecnico e semplice).

Un solo controllo per tutti i percorsi di pubblicazione: `session_sync.sh land`, le unioni della casa
(`tools/unione_pr.py`) e l'hook di Claude (`tools/hooks/documentazione.py`, stesse regole).
Uso: python -m tools.doc_obbligatoria [base]   (base predefinita: origin/main)
Esito 1 se manca qualcosa. Con DOC_OBBLIGATORIA=avviso scrive l'avviso ma esce con 0 (periodo di prova).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

ESTENSIONI = (".py", ".js", ".sh")
ESCLUSI = ("tests/", "docs/", "runs/", "work/", "tools/hooks/")
# la base arriva dalla riga di comando e finisce negli argomenti di git: niente trattino iniziale, niente «..» (Sonar S8705)
BASE_VALIDA = re.compile(r"[A-Za-z0-9_][\w./-]{0,99}")


def e_codice(percorso: str) -> bool:
    return percorso.endswith(ESTENSIONI) and not percorso.startswith(ESCLUSI)


def manca_documentazione(file_cambiati) -> list[str]:
    """Le frasi di ciò che manca; lista vuota se non c'è codice cambiato o i documenti ci sono."""
    file_cambiati = list(file_cambiati)
    if not any(e_codice(f) for f in file_cambiati):
        return []
    mancano = []
    if not any(f == "docs/ARCHITETTURA.md" or f.startswith("docs/architettura/") for f in file_cambiati):
        mancano.append("la documentazione tecnica (docs/ARCHITETTURA.md o docs/architettura/)")
    if not any(f == "docs/GUIDA_SEMPLICE.md" or f.startswith("docs/guida/") for f in file_cambiati):
        mancano.append("la guida in parole semplici (docs/GUIDA_SEMPLICE.md o docs/guida/)")
    return ["Il codice è cambiato ma manca la documentazione: aggiorna " + " e ".join(mancano) + "."] if mancano else []


def file_cambiati_da(base: str, cwd: str | None = None) -> list[str]:
    """File cambiati da `base` a HEAD; lista vuota se git non risponde o la base non è valida."""
    if not isinstance(base, str) or not BASE_VALIDA.fullmatch(base) or ".." in base:
        return []
    try:
        esito = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=cwd,
                               capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return esito.stdout.splitlines() if esito.returncode == 0 else []


def main(argv: list[str]) -> int:
    base = argv[1] if len(argv) > 1 else "origin/main"
    frasi = manca_documentazione(file_cambiati_da(base))
    for frase in frasi:
        print(frase)
    if frasi and os.environ.get("DOC_OBBLIGATORIA") == "avviso":
        print("(solo avviso: DOC_OBBLIGATORIA=avviso)")
        return 0
    return 1 if frasi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
