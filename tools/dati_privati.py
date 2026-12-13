"""Controllo veloce dei dati privati nei file, con la stessa regola dello scanner del repo pubblico.

Lo scanner vero è tools/pubblico_scanner.py (prima stava fuori dal repo; ordine K74 dell'8/12/2026), quindi lo stesso
controllo vale sul Mac, su Linux e nella copia pubblica. Qui c'è la parte che serve a fermare l'errore prima: una
cartella di utente vera (sotto /Users o /home) nel testo, più le categorie dello scanner senza le parole personali,
che restano fuori dal progetto.
"""
from __future__ import annotations

import functools
import importlib
import re

CASA = re.compile(r"(?:/Users/|/home/|[A-Z]:\\\\?Users\\\\?)([A-Za-z0-9._-]+)")
FINTE = {"utente", "user", "username", "you", "me", "runner", "shared", "name", "nome", "tu", "x", "u",
         "test", "example", "esempio", "..."}
DEROGA = "privato-ok"  # commento sulla riga: il valore è voluto
SCANNER = "tools.pubblico_scanner"
CATEGORIE_ESTERNE = {"cartella-utente", "email", "ip", "rete-privata", "nome-computer", "indirizzo-mac"}
SUGGERIMENTO = ("Nei test e nei documenti usa percorsi neutri: sostituisci /Users/<nome>/ con /home/u/ "
                "(sono ammessi anche /home/utente, /home/user, /home/runner), niente nomi, email o IP veri.")


@functools.lru_cache(maxsize=1)
def _scanner_esterno():
    try:
        return importlib.import_module(SCANNER)
    except Exception:  # lo scanner non deve mai rompere un hook
        return None


def casi(testo: str, percorso: str = "") -> list[tuple[int, str, str]]:
    """Elenco (riga, categoria, valore) dei dati privati trovati; righe con la deroga escluse."""
    righe = testo.split("\n")
    trovati: dict[tuple[int, str, str], None] = {}
    for m in CASA.finditer(testo):
        if m.group(1).lower().rstrip(".") not in FINTE:
            trovati[(testo.count("\n", 0, m.start()) + 1, "cartella-utente", m.group())] = None
    esterno = _scanner_esterno()
    if esterno is not None:
        try:
            for categoria, dove, valore in esterno.casi_nel_testo(testo, percorso, {}):
                if categoria in CATEGORIE_ESTERNE:
                    trovati[(testo.count("\n", 0, dove) + 1, categoria, valore)] = None
        except Exception:
            pass
    return [c for c in trovati if DEROGA not in righe[c[0] - 1]]


def messaggio(percorso: str, trovati: list[tuple[int, str, str]]) -> str:
    elenco = "; ".join(f"riga {r}: {c} «{v}»" for r, c, v in trovati[:5])
    return f"Dati privati in {percorso} ({elenco}). Lo scanner del repo pubblico bloccherebbe la promozione. {SUGGERIMENTO}"
