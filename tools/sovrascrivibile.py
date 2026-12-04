"""Quando un file creato dal Developer si può riscrivere per intero (SEARCH vuoto)."""
import ast

RIGHE_SEGNAPOSTO = 5  # un file così corto è un segnaposto, non lavoro da proteggere


def si_puo_riscrivere(percorso: str, testo: str) -> bool:
    """Vero se il file è quasi vuoto o è un .py che non si legge nemmeno.

    Senza questo il Developer che aveva scritto un file sbagliato (per esempio "... content ...")
    non riusciva più a correggerlo: l'ordine con SEARCH vuoto veniva rifiutato fino al limite dei cicli.
    """
    if len([riga for riga in testo.splitlines() if riga.strip()]) <= RIGHE_SEGNAPOSTO:
        return True
    if percorso.endswith(".py"):
        try:
            ast.parse(testo)
        except SyntaxError:
            return True
    return False
