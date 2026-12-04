"""Stato della casa nel database, con ripiego sul file se il database non risponde."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from tools import stato_db

log = logging.getLogger(__name__)
ATTESA_DB = 2  # secondi al massimo per collegarsi al database


def _connessione():
    """Collegamento rapido al database; None se DATABASE_URL non c'è."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        return None
    import psycopg  # importato qui: senza database non serve

    return psycopg.connect(url, connect_timeout=ATTESA_DB, autocommit=True)


def salva(chiave: str, valore, file: Path, connessione=None) -> None:
    """Scrive sempre sul file e poi prova il database: un errore del database non ferma mai la casa."""
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(valore))
    except OSError as errore:
        log.debug("stato non salvato sul file: %s", errore)
    try:
        con = connessione or _connessione()
        if con is not None:
            stato_db.imposta(chiave, valore, con)
    except Exception as errore:  # il database non deve mai fermare la casa
        log.debug("stato non salvato nel database: %s", errore)


def leggi(chiave: str, file: Path, predefinito=None, connessione=None):
    """Legge dal database; se non risponde o non c'è nulla, dal file; poi il valore predefinito."""
    try:
        con = connessione or _connessione()
        if con is not None:
            trovato = stato_db.leggi(chiave, None, con)
            if trovato is not None:
                return trovato
    except Exception as errore:  # il database non deve mai fermare la casa
        log.debug("stato non letto dal database: %s", errore)
    try:
        return json.loads(file.read_text())
    except (OSError, ValueError):
        return predefinito
