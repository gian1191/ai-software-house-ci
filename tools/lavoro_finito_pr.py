"""Segna come finite le sessioni che parlano di una PR già unita o chiusa."""
import re
from typing import Any

STATI_CHIUSI = ("MERGED", "CLOSED")
RIFERIMENTI = (
    re.compile(r"\bPR[#\s-]?(\d{1,6})(?!\d)", re.IGNORECASE),
    re.compile(r"\bai-house/(\d{1,6})(?!\d)", re.IGNORECASE),
)


def numeri_pr(testo: str) -> list[int]:
    """I numeri di PR citati nel testo, anche come ramo ai-house/<numero>."""
    return [int(numero) for schema in RIFERIMENTI for numero in schema.findall(testo)]


def pr_finita(sessione: dict[str, Any], pr_stato: dict[int, str]) -> bool:
    """Vero se titolo o richiesta citano una PR unita o chiusa."""
    titolo = sessione.get('titolo')
    richiesta = sessione.get('richiesta')
    parti = []
    if isinstance(titolo, str):
        parti.append(titolo)
    if isinstance(richiesta, str):
        parti.append(richiesta)
    testo = ' '.join(parti)
    return any(pr_stato.get(numero) in STATI_CHIUSI for numero in numeri_pr(testo))


def segna_pr(sessioni: list[dict[str, Any]], pr_stato: dict[int, str]) -> list[dict[str, Any]]:
    """Copia delle sessioni, con `finita` su quelle la cui PR è conclusa."""
    return [{**s, "finita": True} if pr_finita(s, pr_stato) else dict(s) for s in sessioni]
