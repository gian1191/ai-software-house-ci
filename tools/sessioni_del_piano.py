"""Di quale sessione è un ramo `ai/lNN-…`, e se per il piano è ancora aperta (ordine O29). Qui si legge e basta.

Il piano è `cervello/grafo.json` nel ramo dei dati `cervello`. Nel dubbio la sessione è aperta: piano che non si legge,
sessione che il piano non conosce, sessione senza ordini, anche un solo ordine non ancora fatto.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from tools import pulizia_rami_locali as locali
from tools import ramo_cervello

GRAFO = "cervello/grafo.json"
_RAMO = re.compile(r"ai/[lL]([0-9]+)")
_NODO = re.compile(r"sessione:L([0-9]+)")


def _finite(grafo: dict) -> set[int]:
    stati = {nodo["id"]: nodo.get("stato") for nodo in grafo["nodi"] if nodo["tipo"] == "ordine"}
    ordini: dict[str, list] = {}
    for filo in grafo["fili"]:
        if filo["tipo"] == "esegue":
            ordini.setdefault(filo["da"], []).append(stati.get(filo["a"]))
    concluse = (_NODO.fullmatch(chi) for chi, suoi in ordini.items() if all(stato == "fatto" for stato in suoi))
    return {int(nome[1]) for nome in concluse if nome}


def finite(cwd: Path, esegui=subprocess.run) -> set[int] | None:
    """I numeri delle sessioni con tutti gli ordini fatti; None se il piano non si legge. Non usa la rete."""
    letto = locali._git(["show", f"{ramo_cervello.RIFERIMENTO}:{GRAFO}"], cwd, esegui)
    if letto.returncode != 0:
        return None
    try:
        return _finite(json.loads(letto.stdout))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def aperta(ramo: str, concluse: set[int] | None) -> bool:
    """Vero se il ramo è di una sessione che il piano non dà per finita. Falso se il nome non è di una sessione."""
    trovato = _RAMO.match(ramo)
    return trovato is not None and (concluse is None or int(trovato[1]) not in concluse)
