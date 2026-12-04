"""Giro delle sessioni superate: le elenca e, solo se richiesto, le mette nel cestino (mai lo svuota)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from tools import sessione_unica_togli, sessioni_superate
from tools.rami_protetti import protetto
from tools.sessione_unica import stato_di

PREFISSO = sessioni_superate.PREFISSO


def _ramo_valido(ramo: str) -> bool:
    return ramo.startswith(PREFISSO) and not protetto(ramo)


def _pr_aperta(ramo: str, esegui) -> int | None:
    r = esegui(["gh", "pr", "list", "--head", ramo, "--state", "open", "--json", "number"], capture_output=True, text=True)
    if r.returncode != 0:
        return -1
    try:
        elenco = json.loads(r.stdout or "[]")
    except ValueError:
        return -1
    return elenco[0]["number"] if elenco else None


def _pulisci(voce: dict, runs_dir: Path, esegui) -> bool:
    """Chiude la PR, toglie la cartella di lavoro e cancella il ramo. False se la PR non si è chiusa."""
    nome = voce["session"]
    ramo = PREFISSO + nome
    if not _ramo_valido(ramo):
        return False
    numero = _pr_aperta(ramo, esegui)
    if numero == -1:
        return False
    if numero is not None:
        chiusa = esegui(["gh", "pr", "close", str(numero), "--comment", f"Sessione superata: {voce['motivo']}."], capture_output=True, text=True)
        if chiusa.returncode != 0:
            return False
    lavoro = runs_dir / nome / "worktree"
    if lavoro.is_dir():
        esegui(["git", "worktree", "remove", "--force", str(lavoro)], capture_output=True, text=True)
    esegui(["git", "branch", "-D", ramo], capture_output=True, text=True)
    esegui(["git", "push", "origin", "--delete", ramo], capture_output=True, text=True)
    return True


GIORNI_FERMA = 7  # oltre, nel registro scrivo da quanto la sessione è ferma (non la tolgo: ha lavoro solo suo)


def _da_quanto(info: dict, ora: float) -> str:
    """« (ferma da N giorni)» se l'ultima attività è più vecchia di GIORNI_FERMA giorni, altrimenti niente."""
    ultima = info.get("last") or 0
    giorni = int((ora - ultima) // 86400) if ultima else 0
    return f" (ferma da {giorni} giorni)" if giorni >= GIORNI_FERMA else ""


def giro(
    runs_dir: Path,
    sommari: list[dict],
    in_main,
    sostituite=(),
    adesso: str = "",
    applica: bool = False,
    esegui=subprocess.run,
) -> dict:
    """Ritorna {"da_togliere", "restano", "spostate"}. Senza applica=True non cambia niente."""
    ora = time.time()
    voci = sessioni_superate.superate(sommari, in_main, sostituite, runs_dir)
    nomi = {v["session"] for v in voci}
    restano = [
        {"session": s["session"], "motivo": "non approvata, il suo lavoro non è ancora in main" + _da_quanto(s, ora)}
        for s in sommari
        if stato_di(s) == "non approvata" and s["session"] not in nomi
    ]
    spostate: list[str] = []
    if applica and voci:
        pronte = [v for v in voci if _pulisci(v, runs_dir, esegui)]
        spostate = sessione_unica_togli.sposta_nel_cestino(runs_dir, pronte, adesso)
    return {"da_togliere": voci, "restano": restano, "spostate": spostate}
