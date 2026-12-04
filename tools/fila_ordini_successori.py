"""Ordini sostituiti: se una versione con la lettera (22 → 22c) è già approvata, quella vecchia si toglie dalla fila."""

from __future__ import annotations

import re
from pathlib import Path

from tools.fila_casa import nome_ordine

LETTERA_DOPO_NUMERO = re.compile(r"(?<=\d)[a-z](?=-|$)")


def senza_lettera(nome: str) -> str:
    return LETTERA_DOPO_NUMERO.sub("", nome)


def approvato(dettaglio: str) -> bool:
    return "approvato dopo" in dettaglio and "non approvato" not in dettaglio


def da_togliere_da_elenco(righe: list[str], stato: dict[str, str]) -> list[tuple[str, str]]:
    approvati: dict[str, str] = {}
    for riga in righe:
        nome = nome_ordine(riga)
        if approvato(stato.get(nome, "")):
            approvati.setdefault(senza_lettera(nome), nome)
    trovati: list[tuple[str, str]] = []
    for riga in righe:
        nome = nome_ordine(riga)
        dettaglio = stato.get(nome, "")
        if approvato(dettaglio) or dettaglio.startswith("avviato"):
            continue
        sostituto = approvati.get(senza_lettera(nome))
        if sostituto:
            trovati.append((riga, f"la sua versione {sostituto} è già approvata"))
    return trovati


def _righe(file: Path) -> list[str]:
    return file.read_text(encoding="utf-8").splitlines() if file.is_file() else []


def da_togliere(cartella: Path) -> list[tuple[str, str]]:
    righe = [r.strip() for r in _righe(cartella / "fila.txt") if r.strip() and not r.strip().startswith("#")]
    stato: dict[str, str] = {}
    for riga in _righe(cartella / "fila-stato.txt"):
        nome, due_punti, resto = riga.partition(":")
        if due_punti:
            stato[nome.strip()] = resto.strip()
    return da_togliere_da_elenco(righe, stato)
