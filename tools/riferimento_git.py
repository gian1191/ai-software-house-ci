"""Controllo di un riferimento git ricevuto da fuori: niente opzioni, niente spazi o caratteri strani."""
import re

_RIFERIMENTO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./@^~-]{0,199}")


def sicuro(valore: str) -> str:
    """Il riferimento (ramo, commit, HEAD~1), se ha forma ordinaria; altrimenti ValueError."""
    if not _RIFERIMENTO.fullmatch(valore):
        raise ValueError(f"riferimento git non valido: {valore!r}")
    return valore


# G15: il foglietto «.gitattributes» del lavoro può dire a git «questi file sono binari» (`*.py -diff`) o far passare
# le righe da un convertitore: un `git diff` normale allora non mostra le righe nuove. Queste tre opzioni le mostrano
# sempre come testo, così come sono salvate.
TESTO = ("--text", "--no-ext-diff", "--no-textconv")


def diff_testo(*argomenti: str) -> list[str]:
    """Gli argomenti per `git diff` che mostra sempre tutte le righe come testo: ["diff", --text…, *argomenti]."""
    return ["diff", *TESTO, *argomenti]
