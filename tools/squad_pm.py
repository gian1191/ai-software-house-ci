"""Wrapper per la squadra: gestisce fallback se la squadra non risponde."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger("squad_pm")

FOGLIO_FALLITA = "squadra-fallita.txt"  # nella cartella della sessione: la squadra ha già fallito


def segna_fallita(run_dir: str) -> None:
    """Scrive subito il segno «squadra fallita» nella cartella della sessione.

    Così resta anche se la casa si ferma prima di salvare lo stato. Se la cartella non c'è
    non fa niente e non dà errore.
    """
    cartella = Path(run_dir) if run_dir else None
    if cartella is None or not cartella.is_dir():
        return
    try:
        (cartella / FOGLIO_FALLITA).write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    except OSError as err:
        log.warning("Segno squadra fallita non scritto: %s", err)


def gia_fallita(run_dir: str) -> bool:
    """Vero se nella cartella della sessione c'è il segno «squadra fallita»."""
    return bool(run_dir) and (Path(run_dir) / FOGLIO_FALLITA).is_file()


def _un_tentativo(
    task: str,
    contesto: str,
    chiama: Callable[[str, list[dict]], str],
    run_squad: Callable[[str, str, Callable], dict],
    emit: Callable[[str], Any]
) -> Optional[str]:
    """
    Chiama run_squad e gestisce il risultato o gli errori.

    Args:
        task: La domanda/task da sottoporre alla squadra.
        contesto: Il contesto informativo.
        chiama: Funzione per chiamare il modello (ruolo, messaggi) -> str.
        run_squad: Funzione della squadra (domanda, contesto, chiama) -> dict.
        emit: Callback per messaggi di stato/log.

    Returns:
        Il testo di final_answer se presente e non vuoto, altrimenti None.
    """
    try:
        risultato = run_squad(task, contesto, chiama)
    except Exception as err:  # noqa: BLE001 - qualsiasi errore: il PM scrive da solo, ma il motivo si registra
        log.warning("Squadra PM fallita (%s): %s", type(err).__name__, str(err)[:300])
        emit("⚠️ La squadra non ha risposto: scrivo il task da solo")
        return None

    if not isinstance(risultato, dict):
        emit("⚠️ La squadra non ha risposto: scrivo il task da solo")
        return None

    final_answer = risultato.get("final_answer")
    if not final_answer or not str(final_answer).strip():
        emit("⚠️ La squadra non ha risposto: scrivo il task da solo")
        return None

    return str(final_answer)


def _con_memoria(chiama: Callable[[str, list[dict]], str]) -> Callable[[str, list[dict]], str]:
    """Ricorda i passi già riusciti, così un nuovo tentativo riparte dal passo fallito.

    Una risposta conta come riuscita solo quando la squadra passa a un altro ruolo.
    """
    riusciti: dict = {}
    in_corso: dict = {}
    ultimo: list = [None]

    def chiama_con_memoria(ruolo: str, messaggi: list[dict]) -> str:
        chiave = (ruolo, repr(messaggi))
        if chiave in riusciti:
            in_corso.clear()
            ultimo[0] = ruolo
            return riusciti[chiave]
        if ultimo[0] is not None and ultimo[0] != ruolo:
            riusciti.update(in_corso)
            in_corso.clear()
        ultimo[0] = ruolo
        testo = chiama(ruolo, messaggi)
        in_corso[chiave] = testo
        return testo

    return chiama_con_memoria


def scrivi_con_squadra(
    task: str,
    contesto: str,
    chiama: Callable[[str, list[dict]], str],
    run_squad: Callable[[str, str, Callable], dict],
    emit: Callable[[str], Any],
    tentativi: int = 1,
    pausa: float = 30,
    dormi: Callable[[float], Any] = time.sleep,
) -> Optional[str]:
    """Come _un_tentativo, ma con tentativi > 1 riprova dal passo fallito aspettando `pausa` secondi."""
    if tentativi <= 1:
        return _un_tentativo(task, contesto, chiama, run_squad, emit)
    chiama_con_memoria = _con_memoria(chiama)
    for numero in range(tentativi):
        if numero:
            emit(f"🔁 Riprendo la squadra dal passo che non ha risposto (tentativo {numero + 1} di {tentativi})")
            dormi(pausa)
        risposta = _un_tentativo(task, contesto, chiama_con_memoria, run_squad, emit)
        if risposta is not None:
            return risposta
    return None
