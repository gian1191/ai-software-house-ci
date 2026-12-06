"""Un ordine d'archivio non serve più rifarlo se è stato tolto dalla fila perché già fatto, o rifatto come «bis»."""
from __future__ import annotations

import re
from pathlib import Path

from tools import pulizia_sessioni_archivia as pa
from tools.fila_casa import nome_ordine


def _radice(nome: str) -> str:
    """«timeout-suite-1-x» e «timeout-suite-3-x-bis» hanno la stessa radice: il numero e il «-bis» non contano."""
    return re.sub(r"-\d+[a-z]?-", "-", nome.removesuffix("-bis"))


def sostituito_in_fila(cartella: Path, ordine: str) -> str:
    """Perché l'ordine non serve più rifarlo: tolto dalla fila perché già fatto, o rifatto in fila con una versione «bis»."""
    for riga in pa._testo(cartella / "fila.txt").splitlines():
        testo = riga.strip()
        if testo.startswith("#"):
            nome = nome_ordine(testo.lstrip("# ").split(" (")[0])
            if nome == ordine and "lavoro già fatto" in testo:
                return "l'ordine è stato tolto dalla fila perché il lavoro era già fatto"
        elif testo and nome_ordine(testo) != ordine and nome_ordine(testo).endswith("-bis") \
                and _radice(nome_ordine(testo)) == _radice(ordine):
            return f"in fila c'è già la sua versione riscritta ({testo})"
    return ""
