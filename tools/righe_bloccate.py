"""Riconosce nelle righe della fila gli ordini fermi in attesa dell'ok di Titolare."""
from __future__ import annotations

from tools import sblocca_attese

MARCATURA = "BLOCCATO-FINO-OK-TITOLARE"


def nomi_bloccati(righe: list[str]) -> list[str]:
    """Nomi degli ordini in attesa con la marcatura, nell'ordine delle righe."""
    attese = (sblocca_attese.riga_in_attesa(riga) for riga in righe)
    return [attesa[0] for attesa in attese if attesa and MARCATURA in attesa[1]]
