"""Riconosce un file Python «gemello»: fa lo stesso lavoro di uno già presente ma ha un altro nome.

Non chiama modelli né la rete. Ogni file diventa un sacchetto di parole (nomi, commenti, testi, tagliate a
5 lettere così «locale» e «locali» sono la stessa); le parole rare pesano più di quelle che ci sono ovunque.
Due file con un sacchetto simile fanno lo stesso lavoro. I file troppo piccoli non si giudicano.
"""
from __future__ import annotations

import ast
import math
import re
from collections import Counter

SOGLIA = 0.5
MIN_PAROLE = 25  # sotto questa quantità di parole diverse un file è troppo piccolo per dire che è un doppione
_PAROLE = re.compile(r"[a-zàèéìòù]{4,}")
_COMUNI = frozenset("""self none true false return import from with that this else elif pass raise class
def tool tools test tests modulo funzione file ramo della delle degli dello sono come solo senza che per una uno
non più già dopo prima tutti tutte niente cosa cose dove quando stesso stessa nome nomi testo riga righe
str list dict path int bool tuple any optional annotations""".split())


def sacchetto(testo: str) -> Counter[str]:
    """Parole (tagliate a 5 lettere) dei nomi, dei commenti e dei testi del file. Se non si legge: vuoto."""
    try:
        albero = ast.parse(testo)
    except SyntaxError:
        return Counter()
    grezze: list[str] = []
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Name):
            grezze.append(nodo.id)
        elif isinstance(nodo, ast.Attribute):
            grezze.append(nodo.attr)
        elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            grezze.append(nodo.name)
        elif isinstance(nodo, ast.arg):
            grezze.append(nodo.arg)
        elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            grezze.append(nodo.value)
    conta: Counter[str] = Counter()
    for pezzo in grezze:
        for parola in _PAROLE.findall(pezzo.lower().replace("_", " ")):
            if parola not in _COMUNI:
                conta[parola[:5]] += 1
    return conta


def _pesi(sacchi: list[Counter[str]]) -> dict[str, float]:
    quanti = Counter(p for s in sacchi for p in s)
    return {p: math.log((1 + len(sacchi)) / (1 + n)) + 1 for p, n in quanti.items()}


def _coseno(a: Counter[str], b: Counter[str], pesi: dict[str, float]) -> float:
    def vettore(s: Counter[str]) -> dict[str, float]:
        return {p: (1 + math.log(n)) * pesi.get(p, 1.0) for p, n in s.items()}
    va, vb = vettore(a), vettore(b)
    prodotto = sum(va[p] * vb[p] for p in va.keys() & vb.keys())
    norma = math.sqrt(sum(x * x for x in va.values())) * math.sqrt(sum(x * x for x in vb.values()))
    return prodotto / norma if norma else 0.0


def gemello(nuovo: str, esistenti: dict[str, str], soglia: float = SOGLIA) -> tuple[str, float] | None:
    """(percorso, somiglianza 0-1) del file esistente più simile al nuovo se arriva alla soglia, altrimenti None."""
    mio = sacchetto(nuovo)
    if len(mio) < MIN_PAROLE:
        return None
    altri = {p: sacchetto(t) for p, t in esistenti.items()}
    pesi = _pesi([mio, *altri.values()])
    migliore: tuple[str, float] | None = None
    for percorso, sacco in altri.items():
        if len(sacco) < MIN_PAROLE:
            continue
        punti = _coseno(mio, sacco, pesi)
        if punti >= soglia and (migliore is None or punti > migliore[1]):
            migliore = (percorso, round(punti, 2))
    return migliore


def classifica(nuovo: str, esistenti: dict[str, str], quanti: int = 2) -> list[tuple[str, float]]:
    """I file più simili con il loro punteggio, anche sotto la soglia (serve a tarare e a spiegare)."""
    mio = sacchetto(nuovo)
    altri = {p: sacchetto(t) for p, t in esistenti.items()}
    pesi = _pesi([mio, *altri.values()])
    punti = sorted(((_coseno(mio, s, pesi), p) for p, s in altri.items()), reverse=True)[:quanti]
    return [(p, round(x, 2)) for x, p in punti]
