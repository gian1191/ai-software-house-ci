"""Memoria breve per i conti lenti dell'ufficio (ordine U03).

Chi chiede la stessa cosa a pochi secondi di distanza riceve la risposta già pronta, invece di far rifare
tutti i conti. Un conto alla volta per ogni chiave: chi arriva mentre il conto è in corso riceve il valore
di prima, se c'è. Se il conto sbaglia resta buono il valore di prima, e l'errore si tiene a mente come un
valore qualsiasi (così non si riprova a ogni domanda).

Uso:
    memoria = CacheBreve(5)
    dati = memoria.prendi("fila", conto_lento)
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger(__name__)


class _Voce:
    """Quello che la memoria sa di una chiave."""

    def __init__(self):
        self.lucchetto = threading.Lock()   # un solo conto alla volta per questa chiave
        self.valore = None
        self.pieno = False      # c'è un valore buono (anche se vecchio)
        self.quando = None      # ora dell'ultimo conto, riuscito o no
        self.errore = False     # l'ultimo conto è andato male
        self.eccezione = None   # l'errore dell'ultimo conto, quando non c'era un valore buono da dare
        self.traccia = None     # dove è nato quell'errore: ridato uguale a ogni domanda, senza allungarsi


class CacheBreve:
    """Tiene in memoria il risultato di `calcola` per `durata` secondi."""

    def __init__(self, durata: float, orologio=time.monotonic):
        self.durata = durata
        self.orologio = orologio
        self._voci: dict = {}
        self._guardia = threading.Lock()

    def _voce(self, chiave) -> _Voce:
        with self._guardia:
            voce = self._voci.get(chiave)
            if voce is None:
                voce = self._voci[chiave] = _Voce()
            return voce

    def _fresca(self, voce: _Voce) -> bool:
        quando = voce.quando
        return quando is not None and self.orologio() - quando < self.durata

    @staticmethod
    def _rendi(voce: _Voce):
        if voce.pieno:
            return voce.valore
        raise voce.eccezione.with_traceback(voce.traccia)

    def prendi(self, chiave, calcola):
        """Il valore in memoria se è fresco; altrimenti lo fa calcolare (una chiamata alla volta per chiave)."""
        voce = self._voce(chiave)
        if self._fresca(voce):
            return self._rendi(voce)
        if not voce.lucchetto.acquire(blocking=not voce.pieno):
            return voce.valore  # un altro sta già facendo il conto: intanto vale quello di prima
        try:
            if self._fresca(voce):  # il conto l'ha appena finito chi era davanti
                return self._rendi(voce)
            try:
                valore = calcola()
            except Exception as errore:
                if voce.pieno:  # chi chiede riceve il valore di prima e non vede l'errore: resta scritto qui
                    log.exception("Conto «%s» non riuscito: resta buona la risposta di prima", chiave)
                voce.eccezione, voce.traccia = (None, None) if voce.pieno else (errore, errore.__traceback__)
                voce.errore = True
                voce.quando = self.orologio()
                return self._rendi(voce)
            voce.valore, voce.pieno, voce.errore, voce.eccezione, voce.traccia = valore, True, False, None, None
            voce.quando = self.orologio()
            return valore
        finally:
            voce.lucchetto.release()

    def in_errore(self, chiave) -> bool:
        """Vero se l'ultimo conto di questa chiave è andato male (il valore dato è quello vecchio)."""
        with self._guardia:
            voce = self._voci.get(chiave)
        return bool(voce and voce.errore)

    def dimentica(self, chiave) -> None:
        """Butta via quello che si sa della chiave: la prossima domanda rifà il conto."""
        with self._guardia:
            self._voci.pop(chiave, None)
