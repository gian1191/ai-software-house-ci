"""Nasconde le sessioni ferme, senza processo vivo, da più di un'ora."""
from typing import Any

SOGLIA_SECONDI = 3600


def da_nascondere(sessione: dict[str, Any]) -> bool:
    """Vero se la sessione è ferma, chiusa e senza scritture da oltre la soglia."""
    if sessione.get("stato") != "ferma" or sessione.get("aperta"):
        return False
    return (sessione.get("secondi") or 0) > SOGLIA_SECONDI


def segna_nascoste(sessioni: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copia delle sessioni, con `nascosta` su quelle da non mostrare."""
    return [{**s, "nascosta": True} if da_nascondere(s) else dict(s) for s in sessioni]
