"""Ordini ancora in fila che sono troppo grandi per i modelli gratuiti: si spezzano prima di provarli."""

from __future__ import annotations

from pathlib import Path

from tools import ordine_troppo_grande


def troppo_grandi(cartella: Path, nomi_in_coda: list[str]) -> list[str]:
    """Nomi (come scritti in fila) degli ordini in coda che citano troppi file. Sola lettura.

    Un ordine senza file leggibile non viene segnalato: meglio provarlo che spezzarlo alla cieca.
    """
    grandi: list[str] = []
    for nome in nomi_in_coda:
        try:
            testo = (cartella / nome).read_text(encoding="utf-8")
        except OSError:
            continue
        if ordine_troppo_grande.troppo_grande(testo):
            grandi.append(nome)
    return grandi
