"""Bozze superate: una bozza della casa verso sviluppo si chiude quando un lavoro unito dopo di lei l'ha resa inutile.

Vale per qualunque titolo, ma solo se tutto concorda: stesso tema (titolo senza commit e numeri), una PR della casa
unita dopo la bozza che tocca tutti i suoi file, e la sessione della bozza ferma da 30 minuti. In dubbio si lascia:
chiudere vuol dire anche cancellare il ramo.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from tools.pr_chiudi import PREFISSO
from tools.rami_protetti import protetto

BASE = "sviluppo"
MINUTI_FERMA = 30
# TEMPORANEO (5/12/2026): le gestisce a mano un altro thread, che prima controlla se il lavoro è già in sviluppo.
# Nessuna regola automatica le chiude. Togliere queste due righe quando ha finito.
ESCLUSE_PR = frozenset({726, 729})
ESCLUSI_RAMI = frozenset({"ai-house/Ai-Software-House-20261204-220235", "ai-house/Ai-Software-House-20261205-005904",
                          "ai/pr-732"})
_VARIABILE = re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b|\d+")
_NOTE_SESSIONE = re.compile(r"docs/(architettura|guida)/ai-software-house-\d{8}-\d{6}-novita\.md")
_UNIONE = re.compile(r"Unione PR (\d+) ")


def esclusa(pr: dict) -> bool:
    return pr.get("number") in ESCLUSE_PR or pr.get("headRefName") in ESCLUSI_RAMI


def tema(titolo: str) -> str:
    return _VARIABILE.sub("#", titolo.lower()).strip()


def sessione_ferma(cartella: str, ramo: str, adesso: float | None = None) -> bool:
    """Vero solo se runs/<sessione> c'è e niente lì dentro è cambiato negli ultimi 30 minuti."""
    sessione = Path(cartella) / "runs" / Path(ramo).name
    try:
        ultimo = max(p.stat().st_mtime for p in (sessione, *sessione.rglob("*")))
    except OSError:
        return False
    return (time.time() if adesso is None else adesso) - ultimo >= MINUTI_FERMA * 60


def _uscita(esegui, comando: list[str], cartella: str) -> str:
    r = esegui(comando, cwd=cartella, capture_output=True, text=True, timeout=120)
    return (r.stdout or "") if r.returncode == 0 else ""


def _dettagli(numero: int, campi: str, cartella: str, esegui) -> dict:
    try:
        dati = json.loads(_uscita(esegui, ["gh", "pr", "view", str(int(numero)), "--json", campi], cartella))
    except ValueError:
        return {}
    return dati if isinstance(dati, dict) else {}


def unite_dopo(quando: str, cartella: str, esegui) -> list[tuple[int, set[str]]]:
    """(numero, file) delle PR della casa unite in origin/sviluppo dopo `quando`, dalla più recente."""
    testo = _uscita(esegui, ["git", "log", f"origin/{BASE}", f"--since={quando}", "--extended-regexp",
                             "--grep", "^Unione PR [0-9]+ \\(ai-house/", "--diff-merges=first-parent",
                             "--name-only", "--format=%x01%s"], cartella)
    trovate = []
    for blocco in testo.split("\x01")[1:]:
        titolo, *file = blocco.splitlines()
        if numero := _UNIONE.match(titolo):
            trovate.append((int(numero[1]), {f for f in file if f}))
    return trovate


def bozza_superata(pr: dict, cartella: str, esegui=subprocess.run, adesso: float | None = None) -> str:
    """Il motivo per chiudere la bozza; vuoto se non vale o se manca anche una sola certezza."""
    ramo = str(pr.get("headRefName", ""))
    if not pr.get("isDraft") or esclusa(pr) or protetto(ramo) or not ramo.startswith(PREFISSO):
        return ""
    if not sessione_ferma(cartella, ramo, adesso):  # controllo locale, prima di chiedere qualcosa a GitHub
        return ""
    bozza = _dettagli(pr["number"], "title,baseRefName,createdAt,files", cartella, esegui)
    suoi = {str(f.get("path")) for f in bozza.get("files") or []}
    suoi = {f for f in suoi if not _NOTE_SESSIONE.fullmatch(f)}
    if bozza.get("baseRefName") != BASE or not suoi or not bozza.get("createdAt"):
        return ""
    for numero, file in unite_dopo(str(bozza["createdAt"]), cartella, esegui):
        if numero != pr["number"] and suoi <= file:
            altra = _dettagli(numero, "title", cartella, esegui)
            if tema(str(altra.get("title", ""))) == tema(str(bozza.get("title", ""))) != "":
                return f"superata dall'unione della PR {numero}"
    return ""
