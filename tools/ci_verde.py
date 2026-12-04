"""Stato dei controlli automatici di GitHub per un commit (usa il comando gh)."""

from __future__ import annotations

import json
import subprocess

VERDE, ROSSO, IN_CORSO, SCONOSCIUTO = "verde", "rosso", "in_corso", "sconosciuto"


def esito_da_giri(giri: list[dict]) -> str:
    """Riassume i giri di CI di un commit. Lista vuota = sconosciuto (la CI non è partita)."""
    if not giri:
        return SCONOSCIUTO
    if any(g.get("status") != "completed" for g in giri):
        return IN_CORSO
    if all(g.get("conclusion") in ("success", "skipped") for g in giri):
        return VERDE
    return ROSSO


def stato_ci(commit: str, repo: str = "") -> str:
    """Chiede a gh i giri del commit. Se gh manca o GitHub non risponde: sconosciuto, mai un errore."""
    argv = ["gh", "run", "list", "--commit", commit, "--json", "status,conclusion"]
    if repo:
        argv += ["--repo", repo]
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
        if res.returncode != 0:
            return SCONOSCIUTO
        return esito_da_giri(json.loads(res.stdout or "[]"))
    except (OSError, subprocess.SubprocessError, ValueError):
        return SCONOSCIUTO
