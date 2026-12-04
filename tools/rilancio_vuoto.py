"""Guardia del rilancio: una sessione già finita non ha niente da riprendere, e i tentativi hanno un tetto."""
from __future__ import annotations

import json
import time
from pathlib import Path

TETTO_TENTATIVI = 2
FINESTRA = 6 * 3600   # secondi: al massimo TETTO_TENTATIVI rilanci in questa finestra
FILE_TENTATIVI = ".rilanci.json"


def sessione_finita(runs_dir: Path, session: str) -> bool:
    """Vero se l'ultimo evento della sessione è session_end: non c'è un punto da cui riprendere."""
    ultimo = None
    try:
        with (Path(runs_dir) / session / "events.jsonl").open(encoding="utf-8") as righe:
            for riga in righe:
                try:
                    evento = json.loads(riga)
                except ValueError:
                    continue
                if isinstance(evento, dict) and evento.get("phase"):
                    ultimo = evento["phase"]
                    # «Interrotta» ha il suo punto da cui riprendere (--thread-id): non è finita.
                    if ultimo == "session_end" and evento.get("outcome") == "interrupted":
                        ultimo = "interrupted"
    except OSError:
        return False
    return ultimo == "session_end"


def _tentativi(runs_dir: Path, session: str, adesso: float) -> list[float]:
    try:
        dati = json.loads((Path(runs_dir) / session / FILE_TENTATIVI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(dati, list):
        return []
    return [float(t) for t in dati if isinstance(t, (int, float)) and adesso - float(t) < FINESTRA]


def registra_tentativo(runs_dir: Path, session: str, adesso: float | None = None) -> None:
    """Annota che la sessione è stata rilanciata ora."""
    adesso = time.time() if adesso is None else adesso
    elenco = _tentativi(runs_dir, session, adesso) + [adesso]
    try:
        (Path(runs_dir) / session / FILE_TENTATIVI).write_text(json.dumps(elenco), encoding="utf-8")
    except OSError:
        pass


def puo_rilanciare(runs_dir: Path, session: str, adesso: float | None = None, solo_tetto: bool = False) -> tuple[bool, str]:
    """(si può, motivo in italiano semplice). Il motivo è vuoto quando si può."""
    adesso = time.time() if adesso is None else adesso
    if not solo_tetto and sessione_finita(runs_dir, session):
        return False, "Questa sessione è già finita: non c'è niente da riprendere. Per rifarla serve un ordine nuovo."
    fatti = _tentativi(runs_dir, session, adesso)
    if len(fatti) >= TETTO_TENTATIVI:
        riparte = time.strftime("%H:%M", time.localtime(min(fatti) + FINESTRA))
        return False, f"Già rilanciata {len(fatti)} volte di recente senza risultato: riprova dopo le {riparte}."
    return True, ""
