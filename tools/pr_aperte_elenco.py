"""Elenco PR aperte da GitHub con cache in memoria (TTL configurabile)."""

from __future__ import annotations

import json
import subprocess
import time
from typing import Callable, List, Dict, Any

# In errore la lista di prima vale al massimo 10 minuti, poi meglio nessuna che una falsa
VECCHIA_DOPO = 600

# Cache di modulo
_cache: List[Dict[str, Any]] | None = None
_cache_timestamp: float = 0.0


def elenco(
    esegui: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ora: Callable[[], float] = time.time,
    scadenza: int = 120,
) -> List[Dict[str, Any]]:
    """
    Restituisce la lista delle PR aperte.
    Usa una cache in memoria valida per `scadenza` secondi.
    In caso di errore (gh fallito, JSON rotto, timeout) restituisce l'ultima cache buona
    solo se ha meno di `VECCHIA_DOPO` secondi, altrimenti [].
    """
    global _cache, _cache_timestamp

    # Cache hit?
    if _cache is not None and (ora() - _cache_timestamp) < scadenza:
        return _cache

    # Cache miss o scaduta → chiama gh
    try:
        res = esegui(
            [
                "gh", "pr", "list",
                "--state", "open",
                "--limit", "100",
                "--json", "number,title,headRefName,url,createdAt"
            ],
            capture_output=True,
            text=True,
            timeout=20,          # ← REQUISITO OBBLIGATORIO
            check=False
        )
        if res.returncode != 0:
            raise subprocess.SubprocessError(f"gh exit {res.returncode}")

        data = json.loads(res.stdout or "[]")
        if not isinstance(data, list):
            raise ValueError("JSON root non è una lista")

        nuove = []
        for pr in data:
            titolo = pr.get("title", "")
            if len(titolo) > 120:
                titolo = titolo[:120]
            nuove.append({
                "numero": pr.get("number"),
                "titolo": titolo,
                "ramo": pr.get("headRefName"),
                "url": pr.get("url"),
                "creata": pr.get("createdAt"),
            })

        _cache = nuove
        _cache_timestamp = ora()
        return nuove

    except (OSError, subprocess.SubprocessError, ValueError, subprocess.TimeoutExpired):
        # In errore: l'ultima lista buona solo se recente, altrimenti lista vuota
        if _cache is not None and (ora() - _cache_timestamp) < VECCHIA_DOPO:
            return _cache
        return []
