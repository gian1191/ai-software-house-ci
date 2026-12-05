"""Regole e ricetta per unire in main una richiesta (PR) di qualunque ramo, ai-house/* o claude/*."""

from __future__ import annotations

import re
import sys

from tools import sonar_correzione
from tools.ramo_base import ramo_base, riferimento
from tools.rami_protetti import protetto

NOME_SONAR = "SonarCloud Code Analysis"
RAMI_PROTETTI = ("main", "master")
_TEMA = re.compile(r"[^A-Za-z0-9]+")
# Le PR della casa non scrivono ancora i documenti: per ora solo avviso, così la fila di unione non si ferma.
# Il ritardo lo mostra tools/doc_giro_settimanale.py. Per renderlo bloccante anche per la casa: "DOC_OBBLIGATORIA=blocca".
AVVISO_DOCUMENTI = "DOC_OBBLIGATORIA=avviso"
_RAMO_VALIDO = re.compile(r"^[A-Za-z0-9/_-]+$")


def tema_pr(numero: int) -> str:
    """Nome del tema di lavoro per una richiesta, per esempio «pr-211»."""
    return f"pr-{int(numero)}"


def controlli_verdi(pr: dict) -> bool:
    """Tutti i controlli sono finiti con successo e Sonar c'è ed è verde."""
    controlli = pr.get("statusCheckRollup") or []
    if not controlli:
        return False
    sonar = False
    for c in controlli:
        esito = c.get("conclusion") or c.get("state")
        if c.get("status") not in (None, "COMPLETED") and c.get("state") is None:
            return False
        if esito not in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            return False
        if c.get("name") == NOME_SONAR and esito == "SUCCESS":
            sonar = True
    return sonar


def pronta(pr: dict) -> bool:
    """Una richiesta si unisce da sola solo se è pronta davvero."""
    if pr.get("isDraft") or pr.get("headRefName") in (*RAMI_PROTETTI, ramo_base()):
        return False
    if pr.get("mergeable") != "MERGEABLE":
        return False
    return controlli_verdi(pr)


def prossima(elenco: list[dict]) -> dict | None:
    """La richiesta pronta col numero più basso (la più vecchia), o None."""
    pronte = [p for p in elenco if pronta(p)]
    return min(pronte, key=lambda p: p["number"]) if pronte else None


def passi_pr(numero: int, ramo: str, radice: str, richiesta: str) -> list[dict]:
    """Ricetta ordinata per unire la richiesta: cartella, unione, salvataggio, revisione firmata, pubblica, chiudi, cancella ramo."""
    if not _RAMO_VALIDO.match(ramo):
        raise ValueError("nome ramo non valido")
    if protetto(ramo) or ramo == ramo_base():
        raise ValueError(f"il ramo {ramo!r} è protetto: non si unisce né si cancella")
    tema = tema_pr(numero)
    lavoro = f"{radice}/work/{tema}"
    controllo_sonar = [sys.executable, "-m", "tools.sonar_conteggio", "controlla"]
    controllo_duplicazione = [sys.executable, "-m", "tools.sonar_duplicazione", "controlla"]
    return [
        {"nome": "crea cartella di lavoro", "comando": ["tools/session_sync.sh", "start", tema], "cartella": radice},
        {"nome": "Sonar prima", "comando": controllo_sonar, "cartella": radice},
        {"nome": "issue Sonar della PR", "comando": [sys.executable, "-m", "tools.sonar_pr", str(numero)], "cartella": radice},
        {"nome": "Gate Sonar della PR", "comando": [sys.executable, "-m", "tools.sonar_gate_condizioni", "pr", str(numero)], "cartella": radice},
        {"nome": "scarica il ramo", "comando": ["git", "fetch", "origin", ramo], "cartella": radice},
        {"nome": "porta il lavoro", "comando": ["git", "merge", "--squash", f"origin/{ramo}"], "cartella": lavoro},
        {"nome": "salva", "comando": ["git", "commit", "-m", f"Unione automatica della PR {numero}"], "cartella": lavoro},
        {"nome": "documentazione obbligatoria", "comando": ["env", AVVISO_DOCUMENTI, sys.executable, "-m", "tools.doc_obbligatoria", riferimento()], "cartella": lavoro},
        {"nome": "numeri nei documenti", "comando": [sys.executable, "-m", "tools.doc_costanti"], "cartella": lavoro},
        {"nome": "revisione firmata", "comando": [".venv/bin/python", "-m", "tools.revisore_cli", tema, "--richiesta", richiesta], "cartella": lavoro},
        {"nome": "Duplicazione prima", "comando": controllo_duplicazione, "cartella": radice},
        {"nome": "pubblica", "comando": ["env", AVVISO_DOCUMENTI, *(f"{k}={v}" for k, v in sonar_correzione.ambiente_land(richiesta).items()), "tools/session_sync.sh", "land", tema], "cartella": radice},
        {"nome": "Sonar dopo", "comando": controllo_sonar, "cartella": radice},
        {"nome": "Duplicazione dopo", "comando": controllo_duplicazione, "cartella": radice},
        {"nome": "documentazione allineata", "comando": [sys.executable, "-m", "tools.doc_allineata"], "cartella": radice},
        {"nome": "chiudi la cartella", "comando": ["tools/session_sync.sh", "finish", tema], "cartella": radice},
        {"nome": "chiudi la richiesta", "comando": ["gh", "pr", "close", str(numero), "-c", f"Unita in {ramo_base()} con revisione firmata."], "cartella": radice},
        {"nome": "cancella il ramo", "comando": ["git", "push", "origin", "--delete", ramo], "cartella": radice},
    ]


def sonar_peggiorato(prima: dict, dopo: dict) -> str | None:
    """Confronta Sonar su main prima e dopo l'unione. Ogni parte: {"gate": "OK"/"ERROR", "nuove": numero}.
    Ferma se il gate era verde e non lo è più, o se le issue nuove sono aumentate. Restituisce il motivo o None."""
    if prima.get("gate") == "OK" and dopo.get("gate") != "OK":
        return "il Quality Gate di Sonar non è più verde dopo l'unione"
    if int(dopo.get("nuove", 0)) > int(prima.get("nuove", 0)):
        return f"dopo l'unione ci sono più issue nuove di Sonar ({prima.get('nuove', 0)} -> {dopo.get('nuove', 0)})"
    return None
