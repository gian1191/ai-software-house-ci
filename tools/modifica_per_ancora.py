"""Modifica un file indicando UNA riga di riferimento (ancora), senza ricopiare blocchi interi."""

from __future__ import annotations

SOGLIA_CONTIENE = 8


def _norm(riga: str) -> str:
    return " ".join(riga.split())


def cerca(testo: str, ancora: str) -> list[int]:
    cercata = _norm(ancora)
    righe = testo.split("\n")
    uguali = [i for i, r in enumerate(righe) if _norm(r) == cercata]
    if uguali or len(cercata) < SOGLIA_CONTIENE:
        return uguali
    return [i for i, r in enumerate(righe) if cercata in _norm(r)]


def _con_rientro(nuovo: str, rientro: str) -> list[str]:
    return [(rientro + r) if r.strip() else r for r in nuovo.strip("\n").split("\n")]


def _rientro(riga: str) -> str:
    return riga[:len(riga) - len(riga.lstrip())]


def inserisci(testo: str, ancora: str, nuovo: str, dopo: bool = True) -> str | None:
    trovate = cerca(testo, ancora)
    if len(trovate) != 1:
        return None
    righe = testo.split("\n")
    i = trovate[0]
    blocco = _con_rientro(nuovo, _rientro(righe[i]))
    posto = i + 1 if dopo else i
    return "\n".join(righe[:posto] + blocco + righe[posto:])


def sostituisci_riga(testo: str, ancora: str, nuovo: str) -> str | None:
    trovate = cerca(testo, ancora)
    if len(trovate) != 1:
        return None
    righe = testo.split("\n")
    i = trovate[0]
    return "\n".join(righe[:i] + _con_rientro(nuovo, _rientro(righe[i])) + righe[i + 1:])


def messaggio(testo: str, ancora: str) -> str:
    trovate = cerca(testo, ancora)
    if not trovate:
        return f"Nessuna riga somiglia a «{ancora}»: scegli una riga che esiste nel file"
    if len(trovate) > 1:
        elenco = ", ".join(str(i + 1) for i in trovate)
        return f"L'ancora compare {len(trovate)} volte (righe {elenco}): scegline una unica o aggiungi la riga sotto"
    return ""
