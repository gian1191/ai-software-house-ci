"""Rilancio di una sessione «non approvata»: è già finita, quindi si crea un ordine nuovo con lo stesso lavoro."""
from __future__ import annotations

import json
from pathlib import Path

from tools import consegne_sessione


def task_originale(runs_dir: Path, session: str) -> str | None:
    """Il testo del lavoro: il primo evento della sessione che lo riporta."""
    try:
        with (Path(runs_dir) / session / "events.jsonl").open(encoding="utf-8") as righe:
            for riga in righe:
                try:
                    evento = json.loads(riga)
                except ValueError:
                    continue
                if isinstance(evento, dict) and str(evento.get("task") or "").strip():
                    return str(evento["task"]).strip()
    except OSError:
        return None
    return None


def comando_nuovo_ordine(python: str, start_house: Path, progetto: Path, task: str, handoff: Path) -> list[str]:
    """Comando che lancia un ordine NUOVO (senza --thread-id) con il vecchio testo e il passaggio di consegne."""
    testo = f"{task}\n\nLeggi prima {handoff}"
    return [python, str(start_house), "--project-path", str(progetto), "--task", testo, "--free", "--sfondo"]


def prepara(runs_dir: Path, session: str, python: str, start_house: Path, progetto: Path) -> list[str] | None:
    """Scrive handoff.md e restituisce il comando; None se non si trova il lavoro originale."""
    task = task_originale(runs_dir, session)
    if not task:
        return None
    handoff = consegne_sessione.consegna(Path(runs_dir), session)
    return comando_nuovo_ordine(python, start_house, progetto, task, handoff)
