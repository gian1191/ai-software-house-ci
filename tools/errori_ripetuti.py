"""Modulo per rilevare errori ripetuti nei cicli di lint/type-check/test."""
import re
from typing import FrozenSet, List, Tuple


def firma(feedback: str) -> FrozenSet[Tuple[str, str]]:
    """
    Estrae le firme degli errori dal feedback di mypy o ruff.
    
    Per mypy: file.py:NN: error: MESSAGGIO  [codice]
    Per ruff: CODICE MESSAGGIO seguito da --> file.py:NN:NN
    
    Ignora le righe 'note:'.
    Restituisce coppie (file, codice+messaggio) SENZA numero di riga.
    """
    risultati: set[Tuple[str, str]] = set()
    
    # Pattern per mypy: file.py:NN: error: MESSAGGIO  [codice]
    mypy_pattern = re.compile(
        r'^([^:\n]{1,300}):\d{1,6}:[ \t]{0,20}(?:error|warning):[ \t]{0,20}(.{1,500}?)\[([^\]\n]{1,100})\]$',
        re.MULTILINE
    )
    
    for match in mypy_pattern.finditer(feedback):
        file_path = match.group(1)
        messaggio = match.group(2).strip()
        codice = match.group(3).strip()
        codice_messaggio = f"{codice} {messaggio}"
        risultati.add((file_path, codice_messaggio))
    
    # Pattern per ruff: CODICE MESSAGGIO seguito da --> file.py:NN:NN
    ruff_pattern = re.compile(
        r'^([A-Z]\d{1,6})[ \t]{1,20}(.{1,500}?)\n\s{0,20}-->[ \t]{0,20}(.{1,300}):\d{1,6}:\d{1,6}$',
        re.MULTILINE
    )
    
    for match in ruff_pattern.finditer(feedback):
        codice = match.group(1)
        messaggio = match.group(2).strip()
        file_path = match.group(3)
        codice_messaggio = f"{codice} {messaggio}"
        risultati.add((file_path, codice_messaggio))
    
    return frozenset(risultati)


def a_liste(storico: List[FrozenSet[Tuple[str, str]]]) -> List[List[List[str]]]:
    """Lo storico come liste ordinate: si può salvare nello stato del grafo (checkpoint)."""
    return [[list(coppia) for coppia in sorted(firma_ciclo)] for firma_ciclo in storico]


def da_liste(storico) -> List[FrozenSet[Tuple[str, str]]]:
    """Il contrario di a_liste: dallo stato si torna a insiemi di coppie."""
    return [frozenset((file, codice) for file, codice in firma_ciclo) for firma_ciclo in storico or []]


def ripetuti(storico: List[FrozenSet[Tuple[str, str]]], minimo: int = 2) -> List[str]:
    """
    Restituisce i file la cui coppia (file, codice+messaggio) compare in TUTTI
    gli ultimi `minimo` elementi dello storico, senza doppioni.
    """
    if len(storico) < minimo:
        return []
    
    ultimi = storico[-minimo:]
    
    if not ultimi:
        return []
    
    comune = set(ultimi[0])
    for s in ultimi[1:]:
        comune &= set(s)
    
    file_ripetuti = sorted({file_path for file_path, _ in comune})
    
    return file_ripetuti


def istruzione(file: List[str]) -> str:
    """
    Genera l'istruzione per riscrivere per intero i file con errori ripetuti.
    """
    if not file:
        return ""
    
    nomi = ", ".join(file)
    return (
        f"Lo stesso errore è rimasto uguale per 2 cicli di fila: non ritoccarlo a pezzi. "
        f"Riscrivi PER INTERO, con un solo blocco FILE / SEARCH vuoto / REPLACE, "
        f"questi file: {nomi}. Parti dal codice vero mostrato e correggi anche l'errore."
    )
