"""Giro delle sessioni superate: le elenca e, solo se richiesto, le mette nel cestino (mai lo svuota)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from tools import pulizia_rami_remoti, sessione_attiva, sessione_unica_togli, sessioni_superate, workspace
from tools.pulizia_sessioni_inutili import _vivo
from tools.rami_protetti import comando_cancella, protetto
from tools.sessione_unica import stato_di

PREFISSO = sessioni_superate.PREFISSO


def _ramo_valido(ramo: str) -> bool:
    return ramo.startswith(PREFISSO) and not protetto(ramo)


def _pr_aperta(ramo: str, esegui, **dove) -> int | None:
    r = esegui(["gh", "pr", "list", "--head", ramo, "--state", "open", "--json", "number"], capture_output=True, text=True, **dove)
    if r.returncode != 0:
        return -1
    try:
        elenco = json.loads(r.stdout or "[]")
    except ValueError:
        return -1
    return elenco[0]["number"] if elenco else None


def _punte(casa: Path, ramo: str, esegui) -> tuple[str, str] | None:
    """(commit del ramo sul Mac, commit del ramo su origin); "" se lì il ramo non c'è, None se git non risponde."""
    qui = pulizia_rami_remoti._git(esegui, casa, "for-each-ref", "--format=%(objectname)", f"refs/heads/{ramo}")
    su = pulizia_rami_remoti._sul_remoto(esegui, casa, f"refs/heads/{ramo}")
    return None if qui.returncode != 0 or su is None else (qui.stdout.strip(), su)


def _copia_al_sicuro(casa: Path, ramo: str, punte: tuple[str, str], esegui) -> bool:
    """True se ogni commit in punta (il ramo sul Mac può essere diverso da quello su origin) ha su origin il suo
    tag archivio/…, spinto e riletto. Una copia di prima non si sovrascrive mai."""
    if punte[1] and punte[1] != punte[0]:  # per spingere il tag il commit di origin deve essere anche qui
        pulizia_rami_remoti._git(esegui, casa, "fetch", "-q", "origin", f"refs/heads/{ramo}")
    return all(pulizia_rami_remoti._salva_tag(esegui, casa, ramo, sha) for sha in sorted(set(punte) - {""}))


def _cartella_da_tenere(lavoro: Path, punta: str) -> bool:
    """True se nella cartella c'è lavoro che la copia del ramo non ha: file non salvati, o un altro commit."""
    testa = workspace.lancia_git(lavoro, "rev-parse", "HEAD", text=True)
    return testa.returncode != 0 or testa.stdout.strip() != punta or not workspace.tutto_salvato(lavoro)


def _pulisci(voce: dict, runs_dir: Path, esegui) -> bool:
    """Copia il ramo su origin, chiude la PR, toglie la cartella di lavoro e cancella il ramo.

    False se la sessione resta: la copia non è riuscita, la cartella ha lavoro non salvato o la PR non si è chiusa.
    Fino alla copia riuscita non si tocca niente."""
    nome = voce["session"]
    ramo = PREFISSO + nome
    if not _ramo_valido(ramo):
        return False
    casa = runs_dir.parent  # ogni comando lavora sul deposito di queste sessioni, da qualunque cartella si parta
    dove = {"cwd": str(casa), "capture_output": True, "text": True}
    numero = _pr_aperta(ramo, esegui, cwd=str(casa))
    punte = _punte(casa, ramo, esegui)
    if numero == -1 or punte is None:
        return False
    lavoro = runs_dir / nome / "worktree"
    if lavoro.is_dir() and _cartella_da_tenere(lavoro, punte[0]):
        return False
    if not _copia_al_sicuro(casa, ramo, punte, esegui):
        return False
    if numero is not None:
        chiusa = esegui(["gh", "pr", "close", str(numero), "--comment", f"Sessione superata: {voce['motivo']}."], **dove)
        if chiusa.returncode != 0:
            return False
    if lavoro.is_dir() and esegui(["git", "worktree", "remove", str(lavoro.resolve())], **dove).returncode != 0:
        return False
    if _punte(casa, ramo, esegui) != punte:  # qualcuno ci ha lavorato adesso: la copia non basta più
        return False
    if punte[0]:
        esegui(["git", "branch", "-D", ramo], **dove)
    if punte[1]:
        esegui(comando_cancella(ramo), **dove)
    return True


GIORNI_FERMA = 7  # oltre, nel registro scrivo da quanto la sessione è ferma (non la tolgo: ha lavoro solo suo)


def _da_quanto(info: dict, ora: float) -> str:
    """« (ferma da N giorni)» se l'ultima attività è più vecchia di GIORNI_FERMA giorni, altrimenti niente."""
    ultima = info.get("last") or 0
    giorni = int((ora - ultima) // 86400) if ultima else 0
    return f" (ferma da {giorni} giorni)" if giorni >= GIORNI_FERMA else ""


def _sta_lavorando(info: dict, runs_dir: Path) -> bool:
    """True se il suo processo è acceso o ha scritto da poco. Lo stato non basta: l'ufficio chiama «ferma?» una
    sessione accesa che tace da un quarto d'ora, ed «errore» una accesa che ha avuto un errore."""
    return bool(info.get("pid") and _vivo(info["pid"])) or sessione_attiva.eventi_recenti(info["session"], runs_dir)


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
    vive = {s["session"] for s in sommari if _sta_lavorando(s, runs_dir)}
    voci = [v for v in sessioni_superate.superate(sommari, in_main, sostituite, runs_dir) if v["session"] not in vive]
    nomi = {v["session"] for v in voci}
    restano = [
        {"session": s["session"], "motivo": "sta lavorando" if s["session"] in vive
         else "non approvata, il suo lavoro non è ancora in main" + _da_quanto(s, ora)}
        for s in sommari
        if stato_di(s) == "non approvata" and s["session"] not in nomi
    ]
    spostate: list[str] = []
    if applica and voci:
        pronte = [v for v in voci if _pulisci(v, runs_dir, esegui)]
        spostate = sessione_unica_togli.sposta_nel_cestino(runs_dir, pronte, adesso)
    return {"da_togliere": voci, "restano": restano, "spostate": spostate}
