"""Un ordine che aggiunge «from tools import X» senza che tools/X.py esista (né sia creato dall'ordine) non deve partire."""
from __future__ import annotations

import re
from pathlib import Path

from tools import ordine_dipendenze

_IMPORT = re.compile(r"^[+ ]*from\s+tools\s+import\s+(\w[\w, ]*)$", re.MULTILINE)
_IMPORT_PUNTATO = re.compile(r"^[+ ]*from\s+tools\.(\w+)\s+import\b", re.MULTILINE)


def moduli_importati(testo: str) -> list[str]:
    """Moduli di tools importati nelle righe del testo, senza doppioni, nell'ordine in cui compaiono."""
    trovati: list[str] = []
    for riga in _IMPORT.findall(testo):
        for nome in riga.split(","):
            nome = nome.strip().split(" as ")[0].strip()
            if nome and nome not in trovati:
                trovati.append(nome)
    for nome in _IMPORT_PUNTATO.findall(testo):
        if nome not in trovati:
            trovati.append(nome)
    return trovati


def moduli_mancanti(testo: str, radice: Path, ramo: str | None = None) -> list[str]:
    """Percorsi tools/X.py importati dall'ordine che sul ramo di lavoro non esistono e che l'ordine non crea."""
    creati = set(ordine_dipendenze.file_nuovi(testo))
    mancanti: list[str] = []
    for nome in moduli_importati(testo):
        percorso = f"tools/{nome}.py"
        if percorso in creati or ordine_dipendenze.presente(radice, f"tools/{nome}", ramo):
            continue
        if not ordine_dipendenze.presente(radice, percorso, ramo):
            mancanti.append(percorso)
    return mancanti
