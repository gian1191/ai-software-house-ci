"""Quale sessione tenere quando lo stesso ordine ha più sessioni."""

from __future__ import annotations


def stato_di(info: dict) -> str:
    """Stato semplice di un sommario di sessione: in corso, approvata, scartata, non approvata."""
    stato = str(info.get("status") or "").lower()
    if stato in ("in corso", "rilanciata"):
        return "in corso"
    if stato == "approvata" or info.get("approved") is True:
        return "approvata"
    if stato == "chiusa":
        return "scartata"
    return "non approvata"


def _piu_recente(gruppo: list[dict]) -> dict:
    return max(gruppo, key=lambda s: (s.get("last") or 0, s.get("started") or 0))


def scegli(gruppo: list[dict]) -> dict:
    """La sessione da tenere: la più recente in corso, altrimenti la più recente approvata, altrimenti la più recente."""
    if not gruppo:
        raise ValueError("gruppo vuoto")
    for stato in ("in corso", "approvata"):
        candidate = [s for s in gruppo if stato_di(s) == stato]
        if candidate:
            return _piu_recente(candidate)
    return _piu_recente(gruppo)
