"""G50: l'ambiente della casa per le prove che lanciano `session_sync.sh land`.

Il land si ferma quando lo lancia una sessione di Claude, che si riconosce da queste variabili. Le prove che
fingono il land della casa tolgono le variabili, così girano uguali dal Mac, da una sessione e nella copia pubblica.
"""
from __future__ import annotations

import os
from collections.abc import Mapping

VARIABILI_CLAUDE = frozenset({"CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"})


def senza_claude(ambiente: Mapping[str, str] | None = None) -> dict[str, str]:
    """Una copia dell'ambiente (quello di adesso se non è dato) senza le variabili di una sessione di Claude."""
    sorgente = os.environ if ambiente is None else ambiente
    return {k: v for k, v in sorgente.items() if k not in VARIABILI_CLAUDE}
