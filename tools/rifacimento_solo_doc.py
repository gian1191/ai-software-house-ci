"""Quando a un lavoro buono manca solo la pagina di documentazione, si fa scrivere solo quella.

Invece di rimettere in fila tutto il lavoro come «rilavora-pr-N», nasce un ordine piccolo «documenta-pr-N»
che crea un solo file: docs/guida/pr-<N>-novita.md, sul ramo della PR.
    solo_documentazione("manca la documentazione")  -> True
    solo_documentazione("test rossi")               -> False
    ordine_doc(779, ["tools/x.py"])                 -> testo dell'ordine
"""
from __future__ import annotations

import re

from tools import doc_obbligatoria

SEPARATORI = re.compile(r"\s*(?:[,;.+/]|\be\b|\bed\b)\s*", re.IGNORECASE)
PAROLA_DOC = re.compile(r"\bdocumentazione\b", re.IGNORECASE)


def solo_documentazione(motivo: str) -> bool:
    """Vero se il motivo del mancato ingresso parla solo di documentazione, e di nient'altro."""
    if not isinstance(motivo, str):
        return False
    parti = [p for p in SEPARATORI.split(motivo.strip()) if p.strip()]
    return bool(parti) and all(PAROLA_DOC.search(p) for p in parti)


def nome_ordine(numero_pr: int) -> str:
    return f"documenta-pr-{int(numero_pr)}.txt"


def ordine_doc(numero_pr: int, file_cambiati: list[str]) -> str:
    """Testo di un ordine che crea solo `docs/guida/pr-<n>-novita.md`, sul ramo della PR."""
    numero = int(numero_pr)
    guida = f"docs/guida/pr-{numero}-novita.md"
    codice = [f for f in file_cambiati if doc_obbligatoria.e_codice(f)]
    elenco = "\n".join(f"- {f}" for f in codice) or "- (nessun file di codice)"
    return (
        f"SCOPO: la PR {numero} entra in sviluppo con la sua pagina di spiegazione.\n"
        "AGENTE: costruttore\n"
        f"SPIEGAZIONE SEMPLICE: Il lavoro della PR {numero} è buono, manca solo la paginetta che lo spiega. "
        "Scrivi solo quella, senza rifare il resto.\n"
        f"QUANDO È FATTO, LO VEDI COSÌ: Esiste il file {guida} e la PR non è più bloccata per la documentazione.\n"
        f"PARTE TECNICA: lavora sul ramo della PR {numero}. Crea un solo file nuovo (blocco FILE con SEARCH vuoto): "
        f"{guida}. Scrivi in poche frasi, senza termini tecnici, cosa cambia per chi usa la casa.\n"
        f"File di codice cambiati dalla PR (solo da leggere, non toccarli):\n{elenco}\n"
        f"Criterio di accettazione: esiste {guida} e nient'altro è cambiato.\n"
        "Non modificare altri file.\n"
    )
