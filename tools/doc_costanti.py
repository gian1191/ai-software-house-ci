"""Numeri importanti scritti nei documenti: devono essere gli stessi del codice.

Per ogni riga della tabella legge il valore dal modulo (senza importarlo) e controlla che il documento
lo riporti accanto al nome. Uso: python -m tools.doc_costanti   (esito 1 se un numero non torna)
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

# (modulo, costante, documento)
TABELLA = (
    ("tools/spezza_dopo_bocciature.py", "CICLI_MOLTI", "docs/architettura/05-qualita-e-rilascio.md"),
    ("tools/squad.py", "TOKEN_RISPOSTA_RUOLO", "docs/architettura/02-agenti-e-modelli.md"),
    ("tools/claude_al_lavoro.py", "ACTIVE_SECONDS", "docs/architettura/04-ufficio-virtuale.md"),
)


def valore(radice: Path, modulo: str, nome: str):
    """Valore letterale della costante nel modulo, o None se non c'è."""
    albero = ast.parse((radice / modulo).read_text(encoding="utf-8"))
    for nodo in albero.body:
        if isinstance(nodo, ast.Assign) and any(isinstance(t, ast.Name) and t.id == nome for t in nodo.targets):
            try:
                return ast.literal_eval(nodo.value)
            except ValueError:
                return None
    return None


def disallineati(radice: Path, tabella=TABELLA) -> list[str]:
    radice = Path(radice)
    problemi = []
    for modulo, nome, documento in tabella:
        atteso = valore(radice, modulo, nome)
        if atteso is None:
            problemi.append(f"{nome}: non trovo il valore in {modulo}")
            continue
        if not (radice / documento).exists() and not (radice / "docs" / "architettura").is_dir():
            continue  # in main i documenti di architettura non ci sono: niente da confrontare
        testo = (radice / documento).read_text(encoding="utf-8")
        if not re.search(rf"{re.escape(nome)}[^\n]{{0,40}}?\b{re.escape(str(atteso))}\b", testo):
            problemi.append(f"{nome} vale {atteso} nel codice ({modulo}) ma {documento} non lo riporta")
    return problemi


def main(argv: list[str], radice: Path | None = None) -> int:
    problemi = disallineati(radice or Path.cwd())
    for riga in problemi:
        print(riga)
    return 1 if problemi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
