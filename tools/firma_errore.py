"""Firma errori di una sessione: quanti «SEARCH non corrisponde» ha avuto, e se va fermata e spezzata.

Dati 18-20/11 (74 sessioni): le approvate ne hanno quasi sempre 5 o meno, le bocciate quasi sempre 6 o più.
"""
from __future__ import annotations

import json
from typing import Iterable

SOGLIA_SEARCH = 6
FRASE_SEARCH = "SEARCH non corrisponde"


def firma_sessione(eventi: Iterable[dict]) -> dict[str, int]:
    """{"SEARCH": n}: conta gli eventi con l'errore SEARCH, ignorando la fase session_start."""
    n = 0
    for evento in eventi:
        if not isinstance(evento, dict) or evento.get("phase") == "session_start":
            continue
        if FRASE_SEARCH in json.dumps(evento, ensure_ascii=False):
            n += 1
    return {"SEARCH": n}


def da_fermare(eventi: Iterable[dict], soglia: int = SOGLIA_SEARCH) -> bool:
    """Vero se la sessione ha già SOGLIA errori SEARCH: non serve aspettare gli altri cicli, va spezzata."""
    return firma_sessione(eventi)["SEARCH"] >= soglia


def serie_da_fermare(firme_ultimi_ordini: list[bool]) -> bool:
    """Vero se gli ultimi due ordini sono finiti entrambi con la firma SEARCH: i successivi su file esistenti non partono."""
    return len(firme_ultimi_ordini) >= 2 and all(firme_ultimi_ordini[-2:])
