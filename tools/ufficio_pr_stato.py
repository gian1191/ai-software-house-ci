"""Stato di gestione di ogni PR aperta, letto dal registro della fila (sola lettura)."""

from __future__ import annotations

import re


def stato_pr(numero: int, righe_stato: list[str], righe_fila: list[str]) -> str:
    """Una etichetta in italiano per la PR `numero`."""
    nome = f"rilavora-pr-{numero}"
    inizio = f"{nome}:"
    righe = [r for r in righe_stato if r.startswith(inizio)]
    if righe:
        ultima = righe[-1]
        if " finito " not in ultima:
            return "rilavoro in corso"
        if "approvato dopo" in ultima and "non approvato" not in ultima:
            return "rilavoro approvato: la vecchia PR si può chiudere"
        return "rilavoro non approvato"
    attive = [r.strip() for r in righe_fila if r.strip() == f"{nome}.txt"]
    if attive:
        return "da rilavorare"
    return "in attesa"


def stati(elenco_pr: list[dict], righe_stato: list[str], righe_fila: list[str]) -> dict[int, str]:
    """numero -> etichetta, per tutte le PR dell'elenco (chiave «numero» come in pr_aperte_elenco)."""
    return {pr["numero"]: stato_pr(pr["numero"], righe_stato, righe_fila) for pr in elenco_pr if isinstance(pr.get("numero"), int)}
