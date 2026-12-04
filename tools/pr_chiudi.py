"""Chiude una PR superata (con un commento) e cancella il suo ramo. Mai main, mai rami che non sono della casa."""

from __future__ import annotations

import subprocess

from tools.rami_protetti import protetto

PREFISSO = "ai-house/"
VIETATI = ("main", "master")


def chiudi(numero: int, ramo: str, motivo: str, esegui=subprocess.run) -> tuple[bool, str]:
    """Commenta, chiude la PR e solo dopo cancella il ramo remoto. Se un passo fallisce si ferma e lo dice."""
    if protetto(ramo) or ramo in VIETATI or not ramo.startswith(PREFISSO):
        return False, f"ramo non permesso: {ramo}"
    passi = (["gh", "pr", "comment", str(numero), "--body", f"Chiusa perché superata: {motivo}"],
             ["gh", "pr", "close", str(numero)],
             ["git", "push", "origin", "--delete", ramo])
    for comando in passi:
        esito = esegui(comando, capture_output=True, text=True, timeout=120)
        if esito.returncode != 0:
            return False, f"{' '.join(comando[:3])} non riuscito: la PR {numero} resta com'è da quel passo"
    return True, f"PR {numero} chiusa e ramo {ramo} cancellato"
