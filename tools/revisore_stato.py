"""Stato del Revisore: cosa sta revisionando adesso e gli ultimi esiti, per l'ufficio."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from tools import revisioni_web

STATI = ("in corso", "approvata", "bocciata")


def _cartella(radice) -> Path:
    return Path(radice) / "runs" / "revisioni"


def scrivi_stato(radice, tema: str, stato: str, feedback: str = "") -> bool:
    """Scrive runs/revisioni/stato.json. Dà False se lo stato o il tema non sono validi."""
    if stato not in STATI or not isinstance(tema, str):
        return False
    if revisioni_web.TEMA_VALIDO.fullmatch(tema) is None:
        return False
    base = os.path.realpath(radice)
    destinazione = os.path.realpath(os.path.join(base, "runs", "revisioni", "stato.json"))
    if not destinazione.startswith(base + os.sep):
        return False
    os.makedirs(os.path.dirname(destinazione), exist_ok=True)
    dati = {"tema": tema, "stato": stato, "feedback": feedback[:500], "ts": time.time()}
    with open(destinazione, "w", encoding="utf-8") as f:
        f.write(json.dumps(dati, ensure_ascii=False))
    return True


def leggi_stato(radice) -> dict:
    """Legge lo stato attuale; se manca o è rotto dà un dizionario vuoto."""
    try:
        dati = json.loads((_cartella(radice) / "stato.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def ultimi_esiti(radice, quanti: int = 10) -> list[dict]:
    """Ultimi esiti firmati, dal più recente: tema, approvato, feedback breve."""
    file = [p for p in _cartella(radice).glob("*.json") if p.name != "stato.json"]
    file.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    esiti = []
    for p in file[:quanti]:
        try:
            dati = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        esito = dati.get("esito") or {}
        esiti.append({
            "tema": dati.get("tema", p.stem),
            "approvato": bool(esito.get("approvato")),
            "feedback": str(esito.get("feedback", ""))[:300],
        })
    return esiti


def elenco(radice) -> dict:
    """Quello che l'ufficio mostra: stato attuale, ultimi esiti, lavori in attesa."""
    return {
        "stato": leggi_stato(radice),
        "esiti": ultimi_esiti(radice),
        "in_attesa": revisioni_web.lavori_in_attesa(radice),
    }
