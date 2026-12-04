"""PATH completo per trovare `gh`: il servizio launchd dell'ufficio parte con un PATH corto senza /opt/homebrew/bin."""

import os

EXTRA = ("/opt/homebrew/bin", "/usr/local/bin")


def completa(percorso: str, extra=EXTRA) -> str:
    """`percorso` con in coda le cartelle di `extra` che mancano; l'ordine delle esistenti non cambia."""
    cartelle = [c for c in percorso.split(os.pathsep) if c]
    for c in extra:
        if c not in cartelle:
            cartelle.append(c)
    return os.pathsep.join(cartelle)
