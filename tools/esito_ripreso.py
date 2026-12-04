"""Ordine finito male ma poi approvato fuori dalla fila («Rilancia» nell'ufficio): lo segna nello stato, così non si rifà.

La sessione dell'ordine si legge dal suo log (`fila-<nome>.log`), l'esito dagli eventi della sessione.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from tools import percorso_sicuro

SESSIONE = re.compile(r"^🧵 Sessione: ([A-Za-z0-9][A-Za-z0-9._-]{0,80})$", re.MULTILINE)


def _testo(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def sessione_dell_ordine(cartella: Path, nome: str) -> str:
    """La sessione dell'ultimo avvio dell'ordine, stringa vuota se non si sa."""
    try:
        log = percorso_sicuro.dentro(cartella / f"fila-{nome}.log", cartella)
    except ValueError:
        return ""
    trovate = SESSIONE.findall(_testo(log))
    return trovate[-1] if trovate else ""


def approvata(eventi: Path) -> bool:
    """Vero se l'ultimo inizio o fine della sessione è una fine approvata (se è ripartita e lavora ancora, no)."""
    ultimo: dict = {}
    for riga in _testo(eventi).splitlines():
        try:
            evento = json.loads(riga)
        except ValueError:
            continue
        if isinstance(evento, dict) and evento.get("phase") in ("session_start", "session_end"):
            ultimo = evento
    return ultimo.get("phase") == "session_end" and ultimo.get("outcome") == "approved"


def da_segnare(cartella: Path, runs: Path, righe_stato: list[str]) -> list[tuple[str, str]]:
    """(ordine, sessione) degli ordini finiti senza ✅ la cui sessione risulta poi approvata."""
    ultime: dict[str, str] = {}
    for riga in righe_stato:
        nome, due_punti, resto = riga.partition(":")
        if due_punti:
            ultime[nome] = resto.strip()
    trovati = []
    for nome, resto in ultime.items():
        if not resto.startswith("finito") or "✅" in resto:
            continue
        sessione = sessione_dell_ordine(cartella, nome)
        if sessione and approvata(runs / sessione / "events.jsonl"):
            trovati.append((nome, sessione))
    return trovati


def registra(stato: Path, adesso: str | None = None) -> list[str]:
    """Aggiunge allo stato della fila la riga ✅ degli ordini ripresi e approvati; restituisce i loro nomi."""
    testo = _testo(stato)
    cartella = stato.parent
    trovati = da_segnare(cartella, cartella.parent, testo.splitlines())
    if not trovati:
        return []
    quando = adesso or time.strftime("%Y-%m-%d %H:%M:%S")
    righe = "".join(f"{nome}: finito {quando} ✅ approvato (ripreso fuori dalla fila, sessione '{sessione}')\n"
                    for nome, sessione in trovati)
    with open(percorso_sicuro.dentro(stato, cartella), "a", encoding="utf-8") as scritto:
        scritto.write(("" if testo.endswith("\n") else "\n") + righe)
    return [nome for nome, _ in trovati]
