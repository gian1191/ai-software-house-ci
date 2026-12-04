"""Funzioni per determinare se un ramo di sessione è abbandonato."""

import json
from pathlib import Path


def esito_sessione(runs_dir: str, ramo: str) -> str:
    """Restituisce l'esito della sessione dal file events.jsonl.

    Args:
        runs_dir: directory base delle sessioni (es. "runs")
        ramo: nome del ramo (es. "ai-house/Ai-Software-House-20261103-141657")

    Returns:
        "approvata" | "non_approvata" | "interrotta" | "viva_o_ignota"
    """
    prefix = "ai-house/"
    if not ramo.startswith(prefix):
        return "viva_o_ignota"
    nome = ramo[len(prefix):]

    # Protezione path traversal: risolvi e verifica che resti dentro runs_dir
    runs_path = Path(runs_dir).resolve()
    nome_path = (runs_path / nome).resolve()
    if not str(nome_path).startswith(str(runs_path)):
        return "viva_o_ignota"

    events_file = nome_path / "events.jsonl"
    if not events_file.exists():
        return "viva_o_ignota"

    last_session_end_text = None
    try:
        with events_file.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("phase") == "session_end":
                    last_session_end_text = event.get("text", "")
    except OSError:
        return "viva_o_ignota"

    if not last_session_end_text:
        return "viva_o_ignota"

    if last_session_end_text.startswith("✅"):
        return "approvata"
    if last_session_end_text.startswith("⚠️"):
        return "non_approvata"
    if last_session_end_text.startswith("⛔"):
        return "interrotta"
    return "viva_o_ignota"


def abbandonato(esito: str, eta_ore: float, ore_limite: float = 6) -> bool:
    """True se la sessione è da considerare abbandonata.

    Abbandonata = esito in {"non_approvata", "interrotta"} E eta_ore >= ore_limite.
    """
    return esito in ("non_approvata", "interrotta") and eta_ore >= ore_limite
