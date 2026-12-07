'''Controllo delle chiavi mancanti nel dizionario italiano/inglese dell'ufficio.'''

from __future__ import annotations


def chiavi_mancanti(diz: dict[str, dict[str, str]]) -> list[str]:
    '''Chiavi presenti in una sola lingua o con testo vuoto/bianco, in ordine.'''
    chiavi_it = set(diz.get("it", {}))
    chiavi_en = set(diz.get("en", {}))
    problemi: set[str] = chiavi_it ^ chiavi_en
    for lingua in ("it", "en"):
        for chiave, testo in diz.get(lingua, {}).items():
            if not testo or not testo.strip():
                problemi.add(chiave)
    return sorted(problemi)
