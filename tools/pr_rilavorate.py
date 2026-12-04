"""Quali vecchie PR rifiutate si possono chiudere perché rilavorate o spezzate (letto da fila-stato.txt e fila.txt)."""

from __future__ import annotations

import re
import subprocess

from tools import pr_chiudi, pr_superate

FINITO_INIZIO = re.compile(r"^rilavora-pr-(\d+): finito\b")
FINITO_FINE = re.compile(r"approvato dopo \d+ cicli \(sessione '([^']+)'\)$")
SOSTITUITO = re.compile(r"^#\s*rilavora-pr-(\d+)\.txt \(sostituito ([^)]*)\)")


def rilavorate(stato_testo: str) -> dict[int, str]:
    """numero della vecchia PR -> ramo della sessione che l'ha rilavorata (solo se finita approvata)."""
    trovate = {}
    for riga in stato_testo.splitlines():
        riga = riga.strip()
        inizio = FINITO_INIZIO.match(riga)
        fine = FINITO_FINE.search(riga) if inizio else None
        if inizio and fine:
            trovate[int(inizio.group(1))] = pr_chiudi.PREFISSO + fine.group(1)
    return trovate


def da_chiudere(elenco_pr: list[dict], stato_testo: str, cartella: str, esegui=subprocess.run) -> list[tuple[int, str, str]]:
    """(numero, ramo, motivo) delle PR aperte rilavorate il cui nuovo ramo è già in main."""
    nuovi = rilavorate(stato_testo)
    risultato = []
    for pr in elenco_pr:
        ramo = str(pr.get("headRefName", ""))
        nuovo = nuovi.get(pr["number"])
        if not ramo.startswith(pr_chiudi.PREFISSO) or not nuovo:
            continue
        if pr_superate.contenuto_in_main(nuovo, cartella, esegui):
            risultato.append((pr["number"], ramo, f"rilavorata nel ramo {nuovo}, già in main"))
    return risultato


def _ordini(elenco: str) -> list[str]:
    """Nomi degli ordini da un elenco tipo 'a/1 e /2' o 'a/1, b/2 e c': un pezzo che comincia con '/' eredita la base del primo."""
    pezzi = [p for p in elenco.replace(",", " ").split() if p != "e"]
    base = pezzi[0].partition("/")[0] if pezzi and "/" in pezzi[0] else ""
    return [base + p if p.startswith("/") else p for p in pezzi]


def _ordini_sostitutivi(testo: str) -> list[str]:
    """Ordini da '... da X/1 e /2: motivo': la parte dopo ':' è il motivo."""
    dopo_da = testo.rpartition(" da ")[2] if " da " in testo else ""
    return _ordini(dopo_da.partition(":")[0])


def spezzate(fila_testo: str, stato_testo: str) -> dict[int, list[str]]:
    """numero della vecchia PR -> ordini che la sostituiscono, solo se TUTTI sono finiti approvati."""
    approvati = {riga.split(":")[0] for riga in stato_testo.splitlines() if "finito" in riga and "approvato dopo" in riga}
    risultato = {}
    for riga in fila_testo.splitlines():
        trovata = SOSTITUITO.match(riga.strip())
        if not trovata:
            continue
        ordini = _ordini_sostitutivi(trovata.group(2))
        if ordini and all(o in approvati for o in ordini):
            risultato[int(trovata.group(1))] = ordini
    return risultato
