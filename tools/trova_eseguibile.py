"""Trova un eseguibile (es. claude) anche quando il PATH del programma automatico è più corto."""

from __future__ import annotations

import os


def cercare_in(nome: str, cartelle: list[str]) -> str | None:
    for cartella in cartelle:
        if not cartella:
            continue
        percorso = os.path.join(cartella, nome)
        if os.path.isfile(percorso) and os.access(percorso, os.X_OK):
            return percorso
    return None


def posti_soliti(home: str) -> list[str]:
    return [home + "/.local/bin", home + "/.claude/local", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]


def trova(nome: str, path_env: str, home: str) -> str | None:
    return cercare_in(nome, path_env.split(":")) or cercare_in(nome, posti_soliti(home))


def errore_chiaro(nome: str) -> str:
    return f"Il comando {nome} non è nel PATH di questo programma: installalo o aggiungi la sua cartella al PATH del servizio."
