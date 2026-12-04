"""Stato operativo della casa in una tabella chiave-valore su PostgreSQL."""

from __future__ import annotations

import json
import os

TABELLA = "casa_stato"
CREA = f"CREATE TABLE IF NOT EXISTS {TABELLA} (chiave TEXT PRIMARY KEY, valore JSONB NOT NULL, aggiornato TIMESTAMPTZ NOT NULL DEFAULT now())"
SCRIVI = (f"INSERT INTO {TABELLA} (chiave, valore) VALUES (%s, %s::jsonb) "
          "ON CONFLICT (chiave) DO UPDATE SET valore = EXCLUDED.valore, aggiornato = now()")
LEGGI = f"SELECT valore FROM {TABELLA} WHERE chiave = %s"


def _connessione():
    import psycopg  # importato qui: i test non ne hanno bisogno

    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)


def imposta(chiave: str, valore, connessione=None) -> None:
    con = connessione or _connessione()
    con.execute(CREA)
    con.execute(SCRIVI, (chiave, json.dumps(valore)))


def leggi(chiave: str, predefinito=None, connessione=None):
    con = connessione or _connessione()
    con.execute(CREA)
    riga = con.execute(LEGGI, (chiave,)).fetchone()
    return predefinito if riga is None else riga[0]
