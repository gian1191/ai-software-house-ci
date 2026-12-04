"""Controllo minimo prima di pubblicare una PR: dice perché va rifiutata, oppure None."""

from __future__ import annotations

from tools import testo_pr

TITOLO_ASSOLUTO_MAX = 120


def motivo_rifiuto(titolo: str | None, corpo: str | None) -> str | None:
    """Il motivo per cui la PR non va pubblicata, oppure None se va bene."""
    titolo = (titolo or "").strip()
    if not titolo:
        return "titolo vuoto"
    if len(titolo) > TITOLO_ASSOLUTO_MAX:
        return f"titolo più lungo di {TITOLO_ASSOLUTO_MAX} caratteri"
    if titolo.endswith(("(", ":", ",", "-")) or titolo.count("(") != titolo.count(")"):
        return "titolo tagliato a metà"
    if any(titolo.startswith(prefisso) for prefisso in testo_pr.PREFISSI):
        return "titolo con un prefisso non ammesso"
    if not (corpo or "").strip():
        return "corpo vuoto"
    return None
