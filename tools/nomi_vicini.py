"""Correzione automatica dei refusi nei nomi: il test chiama `mod.decid_ai`, il modulo definisce `decidi_ai`.

Il modello gratuito vede l'errore ma non riesce a rifare 40 sostituzioni con i blocchi SEARCH/REPLACE
(sessione 095541 di oggi: 6 cicli sullo stesso refuso). Qui la casa lo corregge da sola, ma solo se il
nome sbagliato ha UN SOLO nome quasi uguale nel modulo.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from tools import api_reale_moduli

PROBLEMA = re.compile(
    r"^(?P<file>[\w./-]{1,200}\.py):(?P<riga>\d{1,6}): (?P<alias>\w{1,100})\.(?P<nome>\w{1,100}) "
    r"non esiste in (?P<modulo>[\w./-]{1,200}\.py):")
SOMIGLIANZA = 0.85


def nome_vicino(nome: str, definiti: list[str]) -> str | None:
    """L'unico nome definito che somiglia a `nome` (>= 0.85), altrimenti None."""
    vicini = difflib.get_close_matches(nome, definiti, n=2, cutoff=SOMIGLIANZA)
    return vicini[0] if len(vicini) == 1 else None


def _dentro(radice: Path, relativo: str) -> Path | None:
    percorso = (radice / relativo).resolve()
    return percorso if radice in percorso.parents and percorso.is_file() else None


def correggi(problemi: list[str], radice: Path) -> list[str]:
    """Riscrive nei file di `radice` i refusi riconosciuti; ritorna le descrizioni di ciò che ha cambiato."""
    radice = Path(radice).resolve()
    fatte: list[str] = []
    fatti: set[tuple[str, str, str]] = set()
    for riga in problemi:
        m = PROBLEMA.match(riga.strip())
        if not m or (m["file"], m["alias"], m["nome"]) in fatti:
            continue
        fatti.add((m["file"], m["alias"], m["nome"]))
        file, modulo = _dentro(radice, m["file"]), _dentro(radice, m["modulo"])
        if not file or not modulo:
            continue
        giusto = nome_vicino(m["nome"], api_reale_moduli.nomi_pubblici(modulo.read_text(encoding="utf-8")))
        if not giusto:
            continue
        testo = file.read_text(encoding="utf-8")
        nuovo = re.sub(rf"\b{re.escape(m['alias'])}\.{re.escape(m['nome'])}\b", f"{m['alias']}.{giusto}", testo)
        if nuovo != testo:
            file.write_text(nuovo, encoding="utf-8")
            fatte.append(f"{m['file']}: {m['alias']}.{m['nome']} → {m['alias']}.{giusto}")
    return fatte
