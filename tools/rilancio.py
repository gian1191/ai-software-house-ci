"""Rilancio dall'ufficio delle sessioni della casa ferme o finite in errore (vale per qualsiasi progetto)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from tools import ferma_tutto, load_guard, rilancio_non_approvata, rilancio_utile, rilancio_vuoto

HOUSE_DIR = Path(__file__).resolve().parent.parent
RILANCIABILI = ("errore", "non approvata", "ferma?", "interrotta", "interrotta?")
SEGNO = ".rilancio"   # file che ricorda l'ultimo rilancio, per non farne due insieme
ATTESA_DOPPIO = 120   # secondi in cui un secondo rilancio della stessa sessione viene rifiutato
VALIDITA_RILANCIO = 1800   # per mezz'ora una sessione rilanciata si mostra «rilanciata», poi torna a dire com'è davvero


def _pid_del_rilancio(segno: Path) -> int | None:
    """Il processo partito con il rilancio, se il segno lo ricorda."""
    try:
        return int(segno.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _processo_vivo(pid: int | None) -> bool | None:
    """Vivo o morto il processo del rilancio; None se non lo sappiamo."""
    if not pid:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError):
        return None
    return True


def rilanciata_il(runs_dir: Path, session: str, ultima_attivita: float, adesso: float | None = None) -> float | None:
    """Quando è stata rilanciata, se il rilancio è recente, il processo è davvero vivo e da allora non ha ancora dato eventi."""
    segno = runs_dir / session / SEGNO
    try:
        quando = segno.stat().st_mtime
    except OSError:
        return None
    adesso = time.time() if adesso is None else adesso
    if _processo_vivo(_pid_del_rilancio(segno)) is False:
        return None   # il processo è già morto: non è «rilanciata», la casa non sta facendo niente
    return quando if quando >= ultima_attivita and adesso - quando < VALIDITA_RILANCIO else None


def rilancio_fallito(runs_dir: Path, session: str, ultima_attivita: float) -> bool:
    """Il rilancio è partito ma il processo è morto senza scrivere nessun evento: va rifatto."""
    segno = runs_dir / session / SEGNO
    try:
        quando = segno.stat().st_mtime
    except OSError:
        return False
    return quando >= ultima_attivita and _processo_vivo(_pid_del_rilancio(segno)) is False


def si_puo_rilanciare(stato: str | None) -> bool:
    """Solo le sessioni in errore, ferme o interrotte: quelle finite bene non si riprendono."""
    return stato in RILANCIABILI


def _progetto_dalla_cartella_di_lavoro(punto_git: Path) -> Path | None:
    """Per le sessioni vecchie: la cartella di lavoro ricorda dove sta il progetto (<progetto>/.git/worktrees/<nome>)."""
    try:
        riga = punto_git.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not riga.startswith("gitdir:"):
        return None
    cartella_git = Path(riga.removeprefix("gitdir:").strip())
    if cartella_git.parent.name != "worktrees":
        return None
    return cartella_git.parent.parent.parent


def progetto_della_sessione(runs_dir: Path, session: str) -> Path | None:
    """Cartella del progetto della sessione: dagli eventi se c'è scritta, altrimenti dalla cartella di lavoro."""
    trovata = None
    try:
        with (runs_dir / session / "events.jsonl").open(encoding="utf-8") as righe:
            for riga in righe:
                try:
                    evento = json.loads(riga)
                except ValueError:
                    continue
                if isinstance(evento, dict) and evento.get("phase") == "session_start" and evento.get("project_path"):
                    trovata = Path(str(evento["project_path"]))
                    break
    except OSError:
        pass
    if trovata is None:
        trovata = _progetto_dalla_cartella_di_lavoro(runs_dir / session / "worktree" / ".git")
    return trovata if trovata is not None and trovata.is_dir() else None


def comando_di_rilancio(progetto: Path, session: str) -> list[str]:
    """Riprende la sessione dove si era fermata, solo con modelli gratuiti, in un processo staccato."""
    return [sys.executable, str(HOUSE_DIR / "start_house.py"), "--project-path", str(progetto),
            "--thread-id", session, "--free", "--sfondo"]


def _eventi(runs_dir: Path, session: str) -> list[dict]:
    eventi: list[dict] = []
    try:
        for riga in (runs_dir / session / "events.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                evento = json.loads(riga)
            except ValueError:
                continue
            if isinstance(evento, dict):
                eventi.append(evento)
    except OSError:
        pass
    return eventi


def rilancia(runs_dir: Path, session: str, stato: str | None, in_corso: int, lancia=subprocess.run) -> dict:
    """Fa ripartire la sessione. Restituisce {"ok": vero/falso, "testo": spiegazione in italiano semplice}."""
    if fermo := ferma_tutto.motivo(runs_dir):
        return {"ok": False, "testo": fermo[0].upper() + fermo[1:] + "."}
    if not si_puo_rilanciare(stato):
        return {"ok": False, "testo": "Questa sessione non è ferma né in errore: non serve rilanciarla."}
    progetto = progetto_della_sessione(runs_dir, session)
    if progetto is None:
        return {"ok": False, "testo": "Non trovo la cartella del progetto di questa sessione, quindi non so dove farla ripartire."}
    nuovo_ordine = stato == "non approvata"   # già finita: si riparte con un ordine nuovo, non con --thread-id
    si_puo, motivo = rilancio_vuoto.puo_rilanciare(runs_dir, session, solo_tetto=nuovo_ordine)
    if not si_puo:
        return {"ok": False, "testo": motivo}
    if not nuovo_ordine:
        utile, motivo = rilancio_utile.rilancio_utile(_eventi(runs_dir, session))
        if not utile:
            return {"ok": False, "testo": motivo}
    segno = runs_dir / session / SEGNO
    morto = rilancio_fallito(runs_dir, session, 0.0)   # processo morto senza eventi: si può riprovare subito
    if segno.exists() and not morto and time.time() - segno.stat().st_mtime < ATTESA_DOPPIO:
        return {"ok": False, "testo": "Questa sessione è già stata rilanciata da pochi istanti: aspetta che riparta."}
    segno.touch()
    rilancio_vuoto.registra_tentativo(runs_dir, session)
    try:
        comando = rilancio_non_approvata.prepara(runs_dir, session, sys.executable, HOUSE_DIR / "start_house.py", progetto) \
            if nuovo_ordine else comando_di_rilancio(progetto, session)
        if comando is None:
            segno.unlink(missing_ok=True)
            return {"ok": False, "testo": "Non trovo il lavoro originale di questa sessione, quindi non so che ordine nuovo creare."}
        risultato = lancia(comando, cwd=HOUSE_DIR, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        segno.unlink(missing_ok=True)
        return {"ok": False, "testo": "Non sono riuscito a far ripartire la casa: controlla che sia tutto acceso e riprova."}
    if getattr(risultato, "returncode", 0):
        segno.unlink(missing_ok=True)
        return {"ok": False, "testo": "La casa non è ripartita (il lancio è finito con un errore): riprova tra poco."}
    trovato = re.search(r"processo (\d+)", str(getattr(risultato, "stdout", "") or ""))
    if trovato:
        segno.write_text(trovato.group(1), encoding="utf-8")   # così si controlla che il processo viva davvero
    if in_corso >= load_guard.LIMITS["sviluppo"]:
        return {"ok": True, "testo": "Rilancio avviato. Ci sono già altri lavori in corso: questa sessione riparte appena si libera un posto."}
    return {"ok": True, "testo": "Rilancio avviato: la casa riparte da dove si era fermata."}
