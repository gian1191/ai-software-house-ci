'''Controllo preventivo del rilancio: blocca una sessione già rifatta il massimo di volte. Non scrive niente.'''
from __future__ import annotations

from pathlib import Path

from tools import rilancio_stato, stati_sessione


def blocco(cartella: Path, stato_ricevuto: str | None) -> dict | None:
    '''La risposta di rifiuto se la sessione non va più rilanciata, altrimenti None.'''
    troppi = not rilancio_stato.puo_rilanciare(cartella)
    if not troppi and stato_ricevuto == 'non approvata':
        # dopo un rilancio il file dice ancora «in corso»: contano i rifacamenti già scritti
        storico = stati_sessione.leggi(cartella)['storico']
        troppi = stati_sessione.rifacimenti(storico) >= stati_sessione.MAX_RIFACIMENTI
    if troppi:
        return {'ok': False, 'testo': rilancio_stato.TESTO_TROPPI_RIFACIMENTI}
    return None
