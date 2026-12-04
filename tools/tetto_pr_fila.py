"""Dice se la fila deve restare ferma perché non c'è posto per un'altra PR."""

from __future__ import annotations

from tools import tetto_pr


def motivo_fermo(nome_ordine: str, aperte: int | None, tetto: int | None = None) -> str | None:
    """None se l'ordine può partire; altrimenti la frase da mostrare in ufficio.

    Vale per ogni ordine, rifacimenti compresi: la PR vecchia di un rifacimento viene chiusa dalla
    pulizia e libera il posto. Se il numero di PR aperte non si conosce (None) la fila non si ferma.
    """
    if aperte is None:
        return None
    limite = tetto_pr.TETTO_PREDEFINITO if tetto is None else tetto
    if tetto_pr.pieno(aperte, limite):
        return f"fila ferma: {aperte} PR aperte (tetto {limite}), non parte {nome_ordine}"
    return None
