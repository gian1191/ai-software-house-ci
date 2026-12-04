"""Pubblicazione degli ordini finiti della fila: PR collegata e se è già in main."""

from __future__ import annotations

import json
import re
from pathlib import Path

ULTIMI_FINITI = 30
FRASI = {
    "in_attesa": "In pubblicazione: la PR aspetta di essere unita in main",
    "pubblicata": "Pubblicato in main",
}


def sessione_da_dettaglio(dettaglio) -> str:
    """Nome della sessione scritto nell'esito di un ordine finito, o stringa vuota."""
    trovato = re.search(r"sessione '([^']+)'", str(dettaglio or ""))
    return trovato.group(1) if trovato else ""


def pr_da_eventi(runs_dir, sessione: str) -> str:
    """Indirizzo dell'ultima PR citata negli eventi della sessione, o stringa vuota."""
    if not sessione or "/" in sessione or ".." in sessione:
        return ""
    percorso = Path(runs_dir) / sessione / "events.jsonl"
    try:
        righe = percorso.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    ultima = ""
    for riga in righe:
        try:
            testo = str(json.loads(riga).get("text") or "")
        except (ValueError, AttributeError):
            continue
        trovato = re.search(r"https://\S+/pull/\d+", testo)
        if trovato:
            ultima = trovato.group(0)
    return ultima


def frase_pubblicazione(stato: str) -> str:
    """La frase in parole semplici per lo stato di pubblicazione, o stringa vuota."""
    return FRASI.get(stato, "")


def con_pubblicazione(voci: list[dict], runs_dir, stato_pr) -> list[dict]:
    """Aggiunge `pubblicazione` e `pr` agli ultimi ordini finiti e approvati.

    stato_pr(sessione, pr_url) deve dare un dizionario con la chiave «stato».
    """
    approvati = [i for i, v in enumerate(voci) if v.get("stato") == "finito" and "non approvat" not in str(v.get("dettaglio", "")).lower()]
    da_vedere = set(approvati[-ULTIMI_FINITI:])
    risultato = []
    for posto, voce in enumerate(voci):
        voce = dict(voce)
        sessione = sessione_da_dettaglio(voce.get("dettaglio")) if posto in da_vedere else ""
        indirizzo = pr_da_eventi(runs_dir, sessione)
        if indirizzo:
            voce["pr"] = indirizzo
            voce["pubblicazione"] = str(stato_pr(sessione, indirizzo).get("stato", ""))
        risultato.append(voce)
    return risultato
