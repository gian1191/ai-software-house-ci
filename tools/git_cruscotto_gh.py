"""Dati di GitHub per la pagina /git dell'ufficio: PR aperte, PR chiuse, ultime esecuzioni (sola lettura, via `gh`)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from tools import controlli_pubblici, copia_accesa

TIMEOUT = 20
TITOLO_MAX = 120
SCADENZA = 15  # secondi: la pagina chiede spesso, gh no
ROSSI = ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE")
IN_CORSO = ("IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED", "EXPECTED")
NEUTRI = ("SKIPPED", "NEUTRAL", "STALE")

_cache: dict[str, Any] = {"quando": 0.0, "dati": None}


def repo_corrente(esegui: Callable = subprocess.run, cartella: Path = Path(".")) -> str | None:
    """«proprietario/nome» del repository: variabile GIT_CRUSCOTTO_REPO, altrimenti l'origin di git."""
    voluto = os.environ.get("GIT_CRUSCOTTO_REPO", "").strip()
    if voluto:
        return voluto
    try:
        risultato = esegui(["git", "remote", "get-url", "origin"], cwd=cartella, capture_output=True,
                           text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    trovato = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?\s*$", risultato.stdout or "")
    return trovato.group(1) if risultato.returncode == 0 and trovato else None


def _stato_voce(voce: dict) -> str | None:
    """verde / rosso / in corso per una voce del rollup; None se non conta (saltata, neutra)."""
    esiti = {str(voce.get(k) or "").upper() for k in ("conclusion", "state")}
    if esiti & set(ROSSI):
        return "rosso"
    if str(voce.get("status") or "").upper() in IN_CORSO or esiti & set(IN_CORSO):
        return "in corso"
    if esiti & set(NEUTRI):
        return None
    if esiti & {"SUCCESS"}:
        return "verde"
    return "in corso"  # nessun esito ancora: non è verde


def _riassumi(stati: list[str]) -> str:
    for scelto in ("rosso", "in corso", "verde"):
        if scelto in stati:
            return scelto
    return "nessuno"


def esito_controlli(rollup: list[dict] | None) -> dict[str, str]:
    """{"ci": ..., "sonar": ...}, ognuno «nessuno», «verde», «rosso» o «in corso»."""
    gruppi: dict[str, list[str]] = {"ci": [], "sonar": []}
    for voce in rollup or []:
        if not isinstance(voce, dict):
            continue
        nome = (voce.get("name") or voce.get("context") or "").lower()
        stato = _stato_voce(voce)
        if stato:
            gruppi["sonar" if "sonar" in nome else "ci"].append(stato)
    return {chiave: _riassumi(stati) for chiave, stati in gruppi.items()}


def _gh(esegui: Callable, cartella: Path, args: list[str]) -> list[dict]:
    """Esegue `gh` e ritorna la lista JSON; [] se gh manca, fallisce o risponde male."""
    try:
        risultato = esegui(["gh"] + args, cwd=cartella, capture_output=True, text=True, timeout=TIMEOUT)
        if risultato.returncode != 0:
            return []
        dati = json.loads(risultato.stdout or "[]")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return []
    return [d for d in dati if isinstance(d, dict)] if isinstance(dati, list) else []


def _titolo(testo: Any) -> str:
    return str(testo or "")[:TITOLO_MAX]


def _elenco(esegui: Callable, cartella: Path, repo: str | None, comando: list[str], campi: str,
            limite: int, stato: str | None = None) -> list[dict]:
    repo = repo or repo_corrente(esegui, cartella)
    if not repo:
        return []
    args = comando + ["list", "--repo", repo, "--limit", str(limite), "--json", campi]
    if stato:
        args += ["--state", stato]
    return _gh(esegui, cartella, args)


def _dalla_copia(esegui: Callable, cartella: Path, repo: str | None) -> bool:
    """Vero per il repo della casa con l'interruttore della copia pubblica acceso."""
    if not copia_accesa.accesa(cartella):
        return False
    return (repo or repo_corrente(esegui, cartella) or "").lower() == controlli_pubblici.REPO_PRIVATO


def _con_la_copia(esegui: Callable, cartella: Path, repo: str | None, elenco: list[dict]) -> list[dict]:
    """I controlli dei rami ai-house/* e ai/* presi dalla PR della copia (la CI privata è ferma); altri rami: com'erano."""
    if not elenco or not _dalla_copia(esegui, cartella, repo):
        return elenco
    gemelle = _elenco(esegui, cartella, controlli_pubblici.REPO_COPIA, ["pr"], "headRefName,statusCheckRollup", 100, "open")
    giri = {g.get("headRefName"): g.get("statusCheckRollup") for g in gemelle}
    risultato = []
    for pr in elenco:
        try:
            nella_copia = controlli_pubblici.ramo_copia(str(pr.get("headRefName", "")))
        except ValueError:  # né ai-house/<nome> né ai/<nome>: la PR resta com'è
            risultato.append(pr)
            continue
        risultato.append({**pr, "statusCheckRollup": giri.get(nella_copia)})
    return risultato


def _repo_ci(esegui: Callable, cartella: Path, repo: str | None) -> str | None:
    return controlli_pubblici.REPO_COPIA if _dalla_copia(esegui, cartella, repo) else repo


def pr_aperte(esegui: Callable = subprocess.run, cartella: Path = Path("."), repo: str | None = None) -> list[dict]:
    """PR aperte con l'esito dei controlli."""
    campi = "number,title,headRefName,baseRefName,url,createdAt,isDraft,statusCheckRollup"
    return [{"numero": p.get("number"), "titolo": _titolo(p.get("title")), "ramo": p.get("headRefName"),
             "base": p.get("baseRefName"), "url": p.get("url"), "creata": p.get("createdAt"),
             "bozza": bool(p.get("isDraft")), **esito_controlli(p.get("statusCheckRollup"))}
            for p in _con_la_copia(esegui, cartella, repo, _elenco(esegui, cartella, repo, ["pr"], campi, 50, "open"))]


def pr_chiuse(esegui: Callable = subprocess.run, cartella: Path = Path("."), repo: str | None = None) -> list[dict]:
    """Ultime 12 PR chiuse (unite o no)."""
    campi = "number,title,headRefName,baseRefName,url,mergedAt,closedAt"
    return [{"numero": p.get("number"), "titolo": _titolo(p.get("title")), "ramo": p.get("headRefName"),
             "base": p.get("baseRefName"), "url": p.get("url"), "unita": bool(p.get("mergedAt")),
             "quando": p.get("mergedAt") or p.get("closedAt")}
            for p in _elenco(esegui, cartella, repo, ["pr"], campi, 12, "closed")]


def esecuzioni_ci(esegui: Callable = subprocess.run, cartella: Path = Path("."), repo: str | None = None) -> list[dict]:
    """Ultime 15 esecuzioni di CI."""
    campi = "name,displayTitle,status,conclusion,headBranch,event,url,createdAt"
    return [{"nome": r.get("name"), "titolo": _titolo(r.get("displayTitle")), "ramo": r.get("headBranch"),
             "evento": r.get("event"), "url": r.get("url"), "quando": r.get("createdAt"),
             "stato": r.get("status"), "esito": r.get("conclusion") or ""}
            for r in _elenco(esegui, cartella, _repo_ci(esegui, cartella, repo), ["run"], campi, 15)]


def cruscotto(esegui: Callable = subprocess.run, cartella: Path = Path("."),
              ora: Callable[[], float] = time.time, scadenza: int = SCADENZA) -> dict:
    """Tutto insieme per la pagina /git, con una cache breve in memoria."""
    adesso = ora()
    if _cache["dati"] is not None and adesso - _cache["quando"] < scadenza:
        return _cache["dati"]
    repo = repo_corrente(esegui, cartella)
    dati = {"repo": repo, "aggiornato": adesso,
            "aperte": pr_aperte(esegui, cartella, repo), "chiuse": pr_chiuse(esegui, cartella, repo),
            "esecuzioni": esecuzioni_ci(esegui, cartella, repo)}
    _cache.update(quando=adesso, dati=dati)
    return dati
