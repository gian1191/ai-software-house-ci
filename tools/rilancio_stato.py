"""Il rilancio non crea una sessione nuova: la stessa sessione cambia stato (non approvata -> da rifare -> in corso)."""

from __future__ import annotations

from pathlib import Path

from tools import stati_sessione

TESTO_TROPPI_RIFACIMENTI = "Questa sessione è già stata rifatta 2 volte: va spezzata o riscritta, non rilanciata ancora."


def puo_rilanciare(cartella: Path) -> bool:
    """Falso se la sessione è «non approvata» ed è già stata rifatta il massimo di volte."""
    corrente = stati_sessione.leggi(cartella)
    if corrente["stato"] != "non approvata":
        return True
    return stati_sessione.rifacimenti(corrente["storico"]) < stati_sessione.MAX_RIFACIMENTI


def annota(cartella: Path, stato_ricevuto: str | None, adesso: str) -> str:
    """Dopo un rilancio riuscito scrive i passaggi di stato; ritorna lo stato finale. «in corso» resta com'è."""
    if stato_ricevuto == "non approvata" and not (cartella / stati_sessione.NOME_FILE).is_file():
        stati_sessione.registra(cartella, "non approvata", "finita senza approvazione", adesso)   # sessione vecchia: lo stato non era scritto
    stato = stati_sessione.leggi(cartella)["stato"]
    if stato == "in corso":
        return stato
    if stato == "non approvata":
        stati_sessione.registra(cartella, "da rifare", f"rilancio dall'ufficio dopo: {stato_ricevuto}", adesso)
    stati_sessione.registra(cartella, "in corso", "ripartita", adesso)
    return "in corso"
