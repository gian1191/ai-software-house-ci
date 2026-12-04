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


def moduli_mancanti(testo: str, radice: Path) -> list[str]:
    """Percorsi tools/X.py importati dall'ordine che non esistono sotto radice e che l'ordine non crea."""
    creati = set(ordine_dipendenze.file_nuovi(testo))
    mancanti: list[str] = []
    for nome in moduli_importati(testo):
        percorso = f"tools/{nome}.py"
        if percorso in creati or (radice / "tools" / nome).is_dir():
            continue
        if not (radice / percorso).is_file():
            mancanti.append(percorso)
    return mancanti
