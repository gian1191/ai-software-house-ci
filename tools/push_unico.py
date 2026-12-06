"""Un solo push alla volta per ramo della copia pubblica: niente giri CI annullati da push ravvicinati.

Ogni nuovo push su un ramo con la CI ancora in corso fa annullare quel giro (55 giri «cancelled» su 100, 6/12).
`proteggi` avvolge la chiamata allo script della copia pubblica (tools.controlli_pubblici.esame):
- se l'albero è già stato inviato su quel ramo, non si invia niente: si legge solo l'esito, via libera;
- se è un albero nuovo e sul ramo c'è un giro CI in corso (da meno di 40 minuti), NON si invia: esito «in attesa»,
  e `aspetta` di controlli_pubblici riprova ogni minuto da solo (attesa nel programma, zero token);
- un solo chiamante alla volta decide e invia (blocco su runs/blocchi/push-<ramo>.lock); chi arriva dopo trova il
  giro già avviato e riparte dall'albero più recente.
Chi aspetta riceve un avviso di 3 righe (tools.avviso_attesa). Stato: runs/blocchi/push-<ramo>.json.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import subprocess
import time
from pathlib import Path

from tools import avviso_attesa

_QUI = Path(__file__).resolve().parent.parent
RADICE = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
REPO_COPIA = "gian1191/ai-software-house-ci"
IN_ATTESA = 3  # stesso codice di tools.promozione_pubblica.IN_ATTESA
STATI_APERTI = {"queued", "in_progress", "waiting", "pending", "requested"}
MASSIMO_GIRO = 40 * 60  # un giro «aperto» da più di 40 minuti è bloccato: non si aspetta più


def _nome(ramo: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in ramo)[:80]


def _file(ramo: str, radice: Path, estensione: str) -> Path:
    return Path(radice) / "runs" / "blocchi" / f"push-{_nome(ramo)}.{estensione}"


def giro_in_corso(ramo: str, esegui=subprocess.run, adesso: float | None = None) -> str | None:
    """Sigla (8 caratteri) del commit con un giro CI in corso sul ramo della copia; None se non ce n'è o GitHub tace."""
    adesso = time.time() if adesso is None else adesso
    try:
        r = esegui(["gh", "run", "list", "-R", REPO_COPIA, "--branch", ramo, "--limit", "10",
                    "--json", "status,headSha,createdAt"], capture_output=True, text=True, timeout=60, check=False)
        elenco = json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    for giro in elenco if isinstance(elenco, list) else []:
        if giro.get("status") in STATI_APERTI and 0 <= adesso - _epoca(giro.get("createdAt")) < MASSIMO_GIRO:
            return str(giro.get("headSha", ""))[:8] or "?"
    return None


def _epoca(testo) -> float:
    try:
        return time.mktime(time.strptime(str(testo), "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
    except ValueError:
        return 0.0


def _inviato(ramo: str, radice: Path) -> str:
    try:
        return str(json.loads(_file(ramo, radice, "json").read_text(encoding="utf-8")).get("albero", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def _segna(ramo: str, albero: str, radice: Path) -> None:
    try:
        _file(ramo, radice, "json").write_text(json.dumps({"albero": albero, "quando": time.time()}), encoding="utf-8")
    except OSError:
        pass


@contextlib.contextmanager
def turno(ramo: str, radice: Path = RADICE):
    """Un chiamante alla volta per ramo; il blocco cade da solo se il processo muore (flock)."""
    file = _file(ramo, radice, "lock")
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "a+", encoding="utf-8") as aperto:
        fcntl.flock(aperto, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(aperto, fcntl.LOCK_UN)


def proteggi(esegui, comando: list[str], albero: str, ramo: str, radice: Path = RADICE, gh=subprocess.run,
             avvisa=avviso_attesa.avvisa) -> subprocess.CompletedProcess:
    """Lancia `comando` (lo script della copia) solo se non annulla un giro in corso dello stesso ramo."""
    with turno(ramo, radice):
        if _inviato(ramo, radice) != albero:  # albero nuovo: lo script farebbe un push
            sigla = giro_in_corso(ramo, gh)
            if sigla:
                avvisa(f"push-{ramo}", f"L'invio sul ramo {ramo} della copia pubblica",
                       f"il giro CI {sigla} dello stesso ramo, ancora in corso",
                       "Riparte da solo appena finisce, con l'albero più recente: non serve fare niente.", radice)
                return subprocess.CompletedProcess(comando, IN_ATTESA, stdout="",
                                                   stderr=f"aspetto che finisca il giro {sigla} di {ramo} prima di un nuovo invio")
        r = esegui(comando, capture_output=True, text=True, timeout=600, check=False)
        if "candidata: " in (r.stdout or ""):  # inviato (o già lì): da ora ogni controllo è solo lettura
            _segna(ramo, albero, radice)
        return r
