"""Riconosce le PR superate: il loro lavoro è già in main, oppure una PR più nuova rifà lo stesso."""

from __future__ import annotations

import subprocess
from tools.ramo_base import riferimento


def contenuto_in_main(ramo: str, cartella: str, esegui=subprocess.run) -> bool:
    """Vero se unire origin/<ramo> a origin/main darebbe lo stesso contenuto di main (niente di nuovo da unire)."""
    unione = esegui(["git", "merge-tree", "--write-tree", riferimento(), f"origin/{ramo}"],
                    cwd=cartella, capture_output=True, text=True, timeout=120)
    albero = esegui(["git", "rev-parse", f"{riferimento()}^{{tree}}"],
                    cwd=cartella, capture_output=True, text=True, timeout=60)
    if unione.returncode != 0 or albero.returncode != 0:
        return False
    prima_riga = (unione.stdout or "").strip().splitlines()[:1]
    return bool(prima_riga) and prima_riga[0].strip() == (albero.stdout or "").strip()


def _corpo(pr: dict) -> str:
    """Il corpo della PR senza la riga «Ordine: … ramo: …», che è diversa per ogni PR."""
    righe = [r for r in str(pr.get("body", "")).splitlines() if not r.startswith("Ordine:")]
    return "\n".join(righe).strip()


def sostituita_da(pr: dict, elenco: list[dict]) -> int | None:
    """Il numero di una PR più nuova con lo stesso testo di partenza (primi 80 caratteri, senza la riga «Ordine:»); None se non c'è."""
    testo = _corpo(pr)[:80]
    if not testo:
        return None
    piu_nuove = [altra["number"] for altra in elenco
                 if altra["number"] > pr["number"] and _corpo(altra)[:80] == testo]
    return min(piu_nuove) if piu_nuove else None
