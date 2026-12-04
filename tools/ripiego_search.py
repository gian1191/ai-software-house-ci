"""Dopo un SEARCH sbagliato: file piccoli si riscrivono interi, file grandi si ritoccano con FUNZIONE o ANCORA.

Retest 22/11: chiedere il file intero di un file grande faceva riscrivere tutto al modello gratuito,
che perdeva codice (o si fermava a 6000 token). Un blocco FUNZIONE/ANCORA non richiede di copiare testo.
"""
from __future__ import annotations

from pathlib import Path

RIGHE_FILE_INTERO = 150  # fino a qui il file intero è sicuro; oltre si chiede un ritocco mirato

REGOLE_RITOCCO = (
    "Non riscrivere il file intero: ritocca solo il pezzo che serve. Per ciascun file usa UNO di questi blocchi:\n"
    "FILE: percorso\nFUNZIONE: nome_della_funzione_o_classe\n<testo nuovo intero della funzione>\n>>>>>>> FINE\n"
    "oppure\nFILE: percorso\nANCORA: <una riga che esiste già nel file, copiata uguale>\n"
    "DOPO: (oppure PRIMA: o SOSTITUISCI:)\n<testo da aggiungere>\n>>>>>>> FINE"
)


def righe_di(worktree: Path, percorso: str) -> int:
    try:
        return len((worktree / percorso).read_text().splitlines())
    except (OSError, UnicodeDecodeError):
        return 0


def dividi(worktree: Path, percorsi: list[str]) -> tuple[list[str], list[str]]:
    """(file da riscrivere interi, file da ritoccare con FUNZIONE/ANCORA)."""
    piccoli = [p for p in percorsi if righe_di(worktree, p) <= RIGHE_FILE_INTERO]
    grandi = [p for p in percorsi if p not in piccoli]
    return piccoli, grandi


def richiesta(worktree: Path, percorsi: list[str]) -> str:
    """Il testo da aggiungere all'istruzione del Developer dopo i blocchi SEARCH sbagliati."""
    piccoli, grandi = dividi(worktree, percorsi)
    testo = "\n\nI blocchi SEARCH/REPLACE non corrispondono al codice."
    if piccoli:
        testo += (" Riscrivi PER INTERO, con il contenuto completo e corretto, questi file: " + ", ".join(piccoli)
                  + ". Per ciascuno un solo blocco `FILE: percorso` con SEARCH vuoto e il file intero "
                  "nel REPLACE, nessuna scorciatoia né commento tipo 'resto invariato'.")
    if grandi:
        testo += f"\nQuesti file sono grandi: {', '.join(grandi)}. " + REGOLE_RITOCCO
    return testo
