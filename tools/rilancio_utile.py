"""Guardia del rilancio: parte solo se può cambiare qualcosa (altrimenti ripete lo stesso errore)."""
from __future__ import annotations

import re

PREFISSO = "❌ Controlli falliti:"
SOGLIA_SEARCH = 6


def firma_errore(testo: str) -> str:
    """'SEARCH' | 'mypy:<dettaglio>' | 'test:<nome>' | 'altro:<primi 30 caratteri>'."""
    corpo = testo.split(PREFISSO, 1)[-1].strip()
    if "SEARCH non corrisponde" in corpo:
        return "SEARCH"
    if "mypy" in corpo or "Type check" in corpo:
        trovato = re.search(r"\[([\w-]+)\]", corpo)
        return f"mypy:{trovato.group(1) if trovato else 'generico'}:{corpo[:30]}"
    prova = re.search(r"(?:FAIL|ERROR): (\w+)", corpo)
    if prova:
        return f"test:{prova.group(1)}"
    return f"altro:{corpo[:30]}"


def _esito(eventi: list[dict]) -> str:
    for e in reversed(eventi):
        if e.get("phase") == "session_end":
            return str(e.get("outcome") or "")
    return ""


def rilancio_utile(eventi: list[dict]) -> tuple[bool, str]:
    """(sì/no, motivo in italiano semplice; vuoto se sì)."""
    falliti = [str(e.get("text", "")) for e in eventi
               if e.get("node") == "Controlli_Automatici" and e.get("phase") == "end" and PREFISSO in str(e.get("text", ""))]
    cerca = sum("SEARCH non corrisponde" in str(e.get("text", "")) for e in eventi if e.get("phase") != "session_start")
    if cerca >= SOGLIA_SEARCH:
        return False, "Troppi errori SEARCH: l'ordine va rifatto con il file intero o spezzato, non rilanciato."
    if _esito(eventi) == "interrupted" or not falliti:
        return True, ""
    if len(falliti) >= 2 and firma_errore(falliti[-1]) == firma_errore(falliti[-2]):
        return False, "Stesso errore negli ultimi due cicli: l'ordine va rifatto con il file intero o spezzato, non rilanciato."
    return True, ""
