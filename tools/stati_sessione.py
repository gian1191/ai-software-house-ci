"""Macchina a stati per la sessione di lavoro.

Gestisce gli stati, le transizioni permesse, il limite di rifacimenti
e la persistenza su file JSON nella cartella della sessione.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

STATI = ("in corso", "non approvata", "da rifare", "spezzata", "approvata", "scartata")

TRANSIZIONI: dict[str, set[str]] = {
    "in corso": {"approvata", "non approvata"},
    "non approvata": {"da rifare", "spezzata", "scartata"},
    "da rifare": {"in corso", "spezzata", "scartata"},
    "spezzata": {"scartata"},
    "approvata": set(),
    "scartata": set(),
}

MAX_RIFACIMENTI = 2
NOME_FILE = "stato-sessione.json"


def puo_passare(da: str, a: str) -> bool:
    """Restituisce True se la transizione da -> a è permessa."""
    return a in TRANSIZIONI.get(da, set())


def rifacimenti(storico: list[dict[str, Any]]) -> int:
    """Conta quante volte nello storico c'è un passaggio verso 'da rifare'."""
    return sum(1 for voce in storico if voce.get("a") == "da rifare")


def cambia(
    corrente: dict[str, Any] | None,
    nuovo: str,
    causa: str,
    adesso: str,
) -> dict[str, Any]:
    """Applica una transizione di stato e restituisce un NUOVO dizionario.

    Args:
        corrente: dict con chiavi "stato" e "storico", oppure None/vuoto.
        nuovo: stato di destinazione.
        causa: motivazione del cambio (obbligatoria per certi stati).
        adesso: timestamp ISO della transizione.

    Returns:
        Nuovo dict con "stato" aggiornato e "storico" esteso.

    Raises:
        ValueError: se la transizione non è permessa, lo stato non esiste,
            la causa è vuota quando richiesta, o si supera MAX_RIFACIMENTI.
    """
    if corrente is None or not corrente:
        stato_attuale = "in corso"
        storico: list[dict[str, Any]] = []
    else:
        stato_attuale = corrente.get("stato", "in corso")
        storico = list(corrente.get("storico", []))

    if nuovo not in STATI:
        raise ValueError(f"stato sconosciuto: {nuovo}")

    if not puo_passare(stato_attuale, nuovo):
        raise ValueError(f"transizione non permessa: {stato_attuale} -> {nuovo}")

    causa_pulita = causa.strip()
    if nuovo in {"non approvata", "da rifare", "spezzata", "scartata"} and not causa_pulita:
        raise ValueError(f"causa obbligatoria per lo stato '{nuovo}'")

    if nuovo == "da rifare" and rifacimenti(storico) >= MAX_RIFACIMENTI:
        raise ValueError("già rifatta 2 volte: va spezzata o scartata")

    nuova_voce = {
        "da": stato_attuale,
        "a": nuovo,
        "causa": causa_pulita,
        "quando": adesso,
    }

    return {
        "stato": nuovo,
        "storico": storico + [nuova_voce],
    }


def leggi(cartella: Path) -> dict[str, Any]:
    """Legge il file di stato dalla cartella della sessione.

    Se il file manca o non è JSON valido, restituisce lo stato iniziale.
    """
    percorso = cartella / NOME_FILE
    if not percorso.is_file():
        return {"stato": "in corso", "storico": []}
    try:
        contenuto = percorso.read_text(encoding="utf-8")
        dati = json.loads(contenuto)
        if not isinstance(dati, dict):
            return {"stato": "in corso", "storico": []}
        stato = dati.get("stato", "in corso")
        storico = dati.get("storico", [])
        if not isinstance(storico, list):
            storico = []
        return {"stato": stato, "storico": storico}
    except (json.JSONDecodeError, OSError):
        return {"stato": "in corso", "storico": []}


def registra(
    cartella: Path,
    nuovo: str,
    causa: str,
    adesso: str,
) -> dict[str, Any]:
    """Legge lo stato attuale, applica il cambio e scrive il file in modo atomico.

    La scrittura avviene su un file temporaneo nella stessa cartella,
    poi os.replace per atomicità.

    Raises:
        ValueError: se il cambio non è permesso (non scrive nulla).
    """
    corrente = leggi(cartella)
    nuovo_stato = cambia(corrente, nuovo, causa, adesso)

    cartella.mkdir(parents=True, exist_ok=True)
    percorso = cartella / NOME_FILE
    temporaneo = cartella / f".{NOME_FILE}.tmp"

    try:
        with temporaneo.open("w", encoding="utf-8") as f:
            json.dump(nuovo_stato, f, ensure_ascii=False, indent=2)
        os.replace(temporaneo, percorso)
    except OSError:
        if temporaneo.exists():
            temporaneo.unlink(missing_ok=True)
        raise

    return nuovo_stato


def ultima_causa(stato: dict[str, Any]) -> str:
    """Restituisce la causa dell'ultimo passaggio nello storico, oppure stringa vuota."""
    storico = stato.get("storico", [])
    if not storico:
        return ""
    ultima = storico[-1]
    return ultima.get("causa", "")
