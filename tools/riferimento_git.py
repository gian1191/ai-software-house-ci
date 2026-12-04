"""Controllo di un riferimento git ricevuto da fuori: niente opzioni, niente spazi o caratteri strani."""
import re

_RIFERIMENTO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./@^~-]{0,199}")


def sicuro(valore: str) -> str:
    """Il riferimento (ramo, commit, HEAD~1), se ha forma ordinaria; altrimenti ValueError."""
    if not _RIFERIMENTO.fullmatch(valore):
        raise ValueError(f"riferimento git non valido: {valore!r}")
    return valore
