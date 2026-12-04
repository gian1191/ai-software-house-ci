"""PR aperte su GitHub con il motivo per cui vanno seguite: in conflitto (da rilavorare) o ferme da troppo (sola lettura)."""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone

SOGLIA_GIORNI = 3  # una PR senza conflitto ma aperta da più di così è «ferma»
VECCHIA_DOPO = 600  # in errore la lista di prima vale al massimo 10 minuti, poi meglio nessuna che una falsa
_cache: tuple[float, list[dict]] | None = None


def motivo(pr: dict, ora: datetime | None = None, soglia: int = SOGLIA_GIORNI) -> str:
    """«in conflitto: da rilavorare», «ferma da N giorni» oppure «» se la PR non richiede attenzione."""
    if pr.get("mergeable") == "CONFLICTING":
        return "in conflitto: da rilavorare"
    if pr.get("mergeable") == "UNKNOWN":
        return "conflitto in verifica"  # GitHub lo calcola dopo ogni cambio di main: non lo do per a posto
    try:
        creata = datetime.fromisoformat(str(pr.get("createdAt", "")).replace("Z", "+00:00"))
    except ValueError:
        return ""
    giorni = ((ora or datetime.now(timezone.utc)) - creata).days
    return f"ferma da {giorni} giorni" if giorni > soglia else ""


def elenco(esegui=subprocess.run, ora=time.time, scadenza: int = 120) -> list[dict]:
    """Tutte le PR aperte: numero, titolo, bozza, ramo di destinazione («verso»: main o sviluppo), motivo («» se a posto). Cache breve; in errore l'ultima buona o []."""
    global _cache
    if _cache and ora() - _cache[0] < scadenza:
        return _cache[1]
    try:
        r = esegui(["gh", "pr", "list", "--state", "open", "--limit", "100",
                    "--json", "number,title,isDraft,mergeable,createdAt,headRefName,baseRefName"],
                   capture_output=True, text=True, timeout=20, check=False)
        if r.returncode != 0:
            raise ValueError("gh fallito")
        dati = json.loads(r.stdout or "[]")
        if not isinstance(dati, list):
            raise ValueError("risposta non valida")
    except (OSError, ValueError, subprocess.SubprocessError):
        return _cache[1] if _cache and ora() - _cache[0] < VECCHIA_DOPO else []
    out = [{"numero": p.get("number"), "titolo": str(p.get("title", ""))[:100], "bozza": bool(p.get("isDraft")),
            "da": "casa" if str(p.get("headRefName", "")).startswith("ai-house/") else "Claude",
            "verso": str(p.get("baseRefName") or "main"), "motivo": motivo(p)} for p in dati]
    if all(p.get("mergeable") != "UNKNOWN" for p in dati):
        _cache = (ora(), out)  # con un controllo ancora in corso non tengo l'esito in cache
    return out
