"""Sezione «Quality Gate Sonar della PR» per il testo che legge il Revisore."""
import re
import sys

from tools import copia_accesa

TITOLO = "Quality Gate Sonar della PR (tutte le condizioni):"
# Frasi con cui il comando dice «non sono riuscito a leggere», diverso da «voto rosso».
NON_LETTO = ("non raggiungibile", "mancante", "non ha ancora un'analisi", "non eseguito")


def sezione_gate_sonar(tema: str, cartella: str, esegui_comando) -> str | None:
    """None se il tema non è una PR; altrimenti il testo con l'esito di tutte le condizioni."""
    trovato = re.fullmatch(r"pr-(\d+)", tema)
    if trovato is None:
        return None
    codice, uscita = esegui_comando(
        [sys.executable, "-m", "tools.sonar_gate_condizioni",
         "copia" if copia_accesa.accesa(cartella) else "pr", trovato.group(1)], cartella
    )
    if codice == 0:
        return f"{TITOLO}\nsuperato\n{uscita}".rstrip()
    if not uscita.strip() or any(frase in uscita for frase in NON_LETTO):
        motivo = uscita.strip() or "risposta non leggibile"
        return f"{TITOLO}\nnon letto: {motivo}"
    return f"{TITOLO}\nNON superati\n{uscita}"
