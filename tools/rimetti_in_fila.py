"""Rimette in fila un ordine finito «Interrotta» per la cartella di lavoro sparita (al massimo 2 volte)."""

from __future__ import annotations

import sys
from pathlib import Path

from tools import percorso_sicuro, sessione_senza_cartella


def rimetti(nome: str, ordine: str, percorso_stato, percorso_fila, massimo: int = 2) -> str | None:
    stato = Path(percorso_stato)
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    if not sessione_senza_cartella.da_rimettere_in_fila(nome, righe, massimo):
        return None
    fila = Path(percorso_fila)
    contenuto = fila.read_text(encoding="utf-8").splitlines() if fila.is_file() else []
    if ordine not in [r.strip() for r in contenuto]:
        posto = 0
        for i, riga in enumerate(contenuto):
            if riga.startswith("# ---"):
                posto = i + 1
        contenuto.insert(posto, ordine)
        with open(fila, "w", encoding="utf-8") as uscita:
            uscita.write("\n".join(contenuto) + "\n")
    return sessione_senza_cartella.motivo(nome)


def principale(argv: list[str]) -> int:
    if len(argv) == 4:
        try:
            stato, fila = percorso_sicuro.dentro(argv[2]), percorso_sicuro.dentro(argv[3])
        except ValueError:
            return 1
        try:
            testo = rimetti(argv[0], argv[1], stato, fila)
        except OSError:
            testo = None
        if testo:
            print(testo)
    return 0


if __name__ == "__main__":
    sys.exit(principale(sys.argv[1:]))
