from __future__ import annotations


def problemi(misure: dict | None) -> list[str]:
    """
    Valuta le misure del telefono e restituisce una lista di difetti in italiano.

    Args:
        misure: Dizionario con chiavi opzionali:
            - sala_in_alto (bool): True se la Sala controllo sta in alto
            - altezza_minima_campi (int | None): altezza minima dei campi in punti
            - scorre_di_lato (bool): True se la pagina scorre di lato

    Returns:
        Lista di stringhe, una per ogni difetto trovato. Lista vuota se nessun difetto
        o se misure è None.
    """
    if misure is None:
        return []

    difetti: list[str] = []

    if misure.get("sala_in_alto") is False:
        difetti.append("La Sala controllo non sta in alto sul telefono.")

    altezza = misure.get("altezza_minima_campi")
    if altezza is not None and altezza < 40:
        difetti.append("I campi dei filtri sono troppo bassi per il dito (meno di 40 punti).")

    if misure.get("scorre_di_lato") is True:
        difetti.append("La pagina scorre di lato sul telefono.")

    return difetti
