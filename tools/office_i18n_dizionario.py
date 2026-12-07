'''Costruisce il dizionario italiano/inglese dei testi della pagina dell'ufficio.'''

from __future__ import annotations

from tools.office_i18n_voci import VOCI


def dizionario() -> dict[str, dict[str, str]]:
    '''Restituisce {"it": {chiave: testo_it}, "en": {chiave: testo_en}}.'''
    return {
        "it": {chiave: it for chiave, it, _ in VOCI},
        "en": {chiave: en for chiave, _, en in VOCI},
    }
