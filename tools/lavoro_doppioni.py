"""Una sola sessione per titolo (la più recente), con quelle al lavoro in cima."""
from typing import Any

STATO_ATTIVO = "lavora"


def _chiave(sessione: dict[str, Any]) -> tuple[str, str]:
    titolo = (sessione.get("titolo") or "").strip().lower()
    if titolo:
        return ("titolo", titolo)
    return ("id", str(sessione.get("id") or id(sessione)))


def _eta(sessione: dict[str, Any]) -> int:
    return sessione.get("secondi") or 0


def una_per_titolo(sessioni: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Toglie i titoli ripetuti e ordina: prima le attive, poi dalla più recente."""
    scelte: dict[tuple[str, str], dict[str, Any]] = {}
    for sessione in sessioni:
        chiave = _chiave(sessione)
        prima = scelte.get(chiave)
        if prima is None or _eta(sessione) < _eta(prima):
            scelte[chiave] = sessione
    return sorted(scelte.values(), key=lambda s: (s.get("stato") != STATO_ATTIVO, _eta(s)))
