"""Controllo di un riferimento git ricevuto da fuori: niente opzioni, niente spazi o caratteri strani."""
from __future__ import annotations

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


# Git scrive tra virgolette i nomi con lettere non inglesi, virgolette, «\» o tab, con codici al posto delle lettere
# ("b/citt\303\240"), e mette un tab in fondo ai nomi con uno spazio. Chi legge la riga «+++ …» del diff passa da qui,
# così nessun file sparisce dai controlli per colpa del suo nome.
_LETTERE = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13}


def _senza_virgolette(nome: str) -> str:
    if len(nome) < 2 or nome[0] != '"' or nome[-1] != '"':
        return nome
    dentro, uscita, i = nome[1:-1], bytearray(), 0
    while i < len(dentro):
        if dentro[i] == "\\" and i + 1 < len(dentro):
            codice = dentro[i + 1:i + 4]
            if len(codice) == 3 and all(c in "01234567" for c in codice):
                uscita.append(int(codice, 8) & 0xFF)
                i += 4
                continue
            seguente = dentro[i + 1]
            uscita.extend(bytes([_LETTERE[seguente]]) if seguente in _LETTERE else seguente.encode())
            i += 2
            continue
        uscita.extend(dentro[i].encode())
        i += 1
    return uscita.decode("utf-8", errors="replace")


def percorso_nuovo(intestazione: str) -> str | None:
    """Da una riga «+++ b/x» (anche «+++ "b/…"») il percorso x del file; None se il file è stato tolto."""
    nome = intestazione[4:]
    if nome.endswith("\t"):
        nome = nome[:-1]
    nome = _senza_virgolette(nome)
    return nome[2:] if nome.startswith("b/") else None
