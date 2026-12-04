"""Sezione «Quality Gate Sonar della PR» per il testo che legge il Revisore."""
import re
import sys


def sezione_gate_sonar(tema: str, cartella: str, esegui_comando) -> str | None:
    """None se il tema non è una PR; altrimenti il testo con l'esito di tutte le condizioni."""
    trovato = re.fullmatch(r"pr-(\d+)", tema)
    if trovato is None:
        return None
    codice, uscita = esegui_comando(
        [sys.executable, "-m", "tools.sonar_gate_condizioni", "pr", trovato.group(1)], cartella
    )
    if codice == 0:
        return f"Quality Gate Sonar della PR (tutte le condizioni):\nsuperato\n{uscita}".rstrip()
    return f"Quality Gate Sonar della PR (tutte le condizioni):\nNON superati\n{uscita}"
