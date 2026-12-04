"""Conta le PR aperte con la riga di comando di GitHub: tutte, tranne la promozione sviluppo → main."""

from __future__ import annotations

import json
import subprocess

from tools import tetto_pr

COMANDO = ["gh", "pr", "list", "--state", "open", "--limit", "200", "--json", "headRefName,baseRefName,number"]


def conta_ai_house(esegui=subprocess.run) -> int | None:
    """Quante PR occupano un posto; None se gh non risponde (nel dubbio la fila non si ferma).

    Il nome è storico (lo chiama lo script della fila): contano anche i rami non ai-house e le PR messe
    da parte, che restano aperte su GitHub."""
    try:
        esito = esegui(COMANDO, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if esito.returncode != 0:
        return None
    try:
        elenco = json.loads(esito.stdout or "[]")
    except ValueError:
        return None
    return sum(1 for pr in elenco
               if not tetto_pr.e_promozione(str(pr.get("headRefName", "")), str(pr.get("baseRefName", ""))))
