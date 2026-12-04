"""Avvisi su un ordine PRIMA che parta: i difetti che oggi si scoprono dopo 7-14 cicli.

Non bloccano l'ordine: finiscono tra gli avvisi che il Developer legge, così sa subito dove sbaglia di solito il
modello gratuito. Sessioni del 25/11: modulo chiamato test_… preso per un test (021555), nomi di funzione non
indicati e test che chiamano nomi inventati (095541), modifiche a file grandi che non si applicano (142447).
"""
from __future__ import annotations

import re
from pathlib import Path

from tools import ordine_dipendenze

MAX_RIGHE_FILE_ESISTENTE = 400
_PERCORSO = re.compile(r"\b((?:tools|tests)/[\w./-]+\.py)\b")
_NOME_FUNZIONE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")


def _senza_percorsi(testo: str) -> str:
    return _PERCORSO.sub(" ", testo)


def avvisi(task: str, radice: Path) -> list[str]:
    """Frasi semplici sui rischi dell'ordine (lista vuota se non ne vede)."""
    nuovi = ordine_dipendenze.file_nuovi(task)
    risultati: list[str] = []
    for p in nuovi:
        if re.fullmatch(r"tools/test_[\w-]+\.py", p):
            risultati.append(f"{p}: un modulo di tools/ che inizia con test_ viene scambiato per un test; "
                             "scegli un nome che non inizi con test_.")
    for p in dict.fromkeys(_PERCORSO.findall(task)):
        if p in nuovi or not (radice / p).is_file():
            continue
        righe = len((radice / p).read_text(errors="replace").splitlines())
        if righe > MAX_RIGHE_FILE_ESISTENTE and not nuovi:
            risultati.append(f"{p} ha {righe} righe e l'ordine lo modifica senza creare un file nuovo: "
                             "il modello gratuito sbaglia spesso i blocchi su file così; meglio file nuovo + una riga di collegamento.")
    if any(p.startswith("tools/") for p in nuovi) and not _NOME_FUNZIONE.search(_senza_percorsi(task)):
        risultati.append("l'ordine crea un modulo ma non indica i nomi delle funzioni: test e codice rischiano di usare "
                         "nomi diversi; scrivi i nomi esatti.")
    return risultati
