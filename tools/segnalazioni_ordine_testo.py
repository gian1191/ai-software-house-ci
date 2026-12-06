"""Testo e nome dell'ordine di correzione per le segnalazioni nuove di Sonar sulla copia pubblica."""
from __future__ import annotations

import hashlib

from tools import copertura_pubblico_auto as auto

PREFISSO = "rilavora-segnalazioni-"


def nome_ordine(ramo: str, elenco: str) -> str:
    impronta = hashlib.sha256((ramo + "\n" + elenco).encode()).hexdigest()[:10]
    return f"{PREFISSO}{impronta}.txt"


def testo_ordine(ramo: str, elenco: str, originale: str) -> str:
    coda = f"\n\n{auto.ORIGINALE}{originale}" if originale else "\n"
    return (f"SPIEGAZIONE SEMPLICE: Sonar sulla copia pubblica ha trovato segnalazioni nuove nel ramo {ramo}. "
            "Finché restano non si pubblica e non si promuove. Ordine scritto dalla casa in automatico.\n\n"
            "PARTE TECNICA: leggi la regola Sonar indicata, correggi la causa nel file indicato senza cambiare il "
            "comportamento e aggiungi una prova in un file di test NUOVO. Mai segnare un falso positivo. "
            "Lancia solo i test toccati.\n\n"
            f"SEGNALAZIONI SONAR:\n{elenco}{coda}")
