"""Controlli di non regressione sulla pagina «Fila della casa» dell'ufficio."""

import re
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
CONDIZIONE = 'if (voce.stato === "in coda") {'
PULSANTE = 'elemento("button", "pill", "Passa per primo")'


def leggi(nome: str) -> str:
    """Il testo di un file della pagina dell'ufficio."""
    return (RADICE / "templates" / "office" / nome).read_text(encoding="utf-8")


def problemi_indice(html: str) -> list[str]:
    """Cosa manca perché la fila si veda nella pagina; elenco vuoto se è tutto a posto."""
    mancano = [] if 'data-filter="fila"' in html else ['in index.html manca data-filter="fila"']
    # U02: il programma può arrivare da solo o dentro il pacco unico /static/tutto.js?p=...,fila_casa.js,...
    pacco = re.search(r'/static/tutto\.js\?p=([^"]+)"', html)
    if "/static/fila_casa.js" not in html and not (pacco and "fila_casa.js" in pacco.group(1).split(",")):
        mancano.append("in index.html manca /static/fila_casa.js")
    return mancano


def blocco_in_coda(script: str) -> str:
    """Il corpo del blocco eseguito solo per gli ordini in coda, trovato contando le parentesi graffe."""
    inizio = script.find(CONDIZIONE)
    if inizio < 0:
        return ""
    corpo = inizio + len(CONDIZIONE)
    aperte = 1
    for posizione in range(corpo, len(script)):
        aperte += {"{": 1, "}": -1}.get(script[posizione], 0)
        if aperte == 0:
            return script[corpo:posizione]
    return ""


def problemi_pulsante(script: str) -> list[str]:
    """Il pulsante «Passa per primo» deve nascere una volta sola e solo per gli ordini in coda."""
    if script.count(PULSANTE) != 1:
        return ["il pulsante «Passa per primo» deve essere creato una volta sola"]
    if PULSANTE not in blocco_in_coda(script):
        return ["il pulsante «Passa per primo» deve nascere solo per gli ordini in coda"]
    return []
