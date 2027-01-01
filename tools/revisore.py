import os
import subprocess

from tools.ramo_base import riferimento

MODELLO = os.environ.get("REVISORE_MODELLO", "claude-code/sonnet")


def diff_del_ramo(radice: str, tema: str) -> tuple[str, str]:
    import re
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", tema):
        raise ValueError("nome del tema non valido")
    r1 = subprocess.run(
        ["git", "-C", radice, "rev-parse", f"ai/{tema}"],
        capture_output=True, text=True,
    )
    r2 = subprocess.run(
        ["git", "-C", radice, "diff", f"{riferimento()}...ai/{tema}"],
        capture_output=True, text=True,
    )
    if r1.returncode != 0 or r2.returncode != 0:
        raise RuntimeError(f"ramo ai/{tema} non trovato o senza differenze da {riferimento()}")
    return r1.stdout.rstrip(), r2.stdout


def per_la_casa(radice: str) -> None:
    """O47: il Revisore legge i lavori della casa, che è di Titolare. Un altro deposito resta «di un cliente»."""
    import model_gateway
    from pathlib import Path
    from tools import modelli_ammessi, recinto
    della_casa = Path(radice).resolve() in recinto.case_della_casa(modelli_ammessi.CASA)
    model_gateway.per_progetto(modelli_ammessi.CASA if della_casa else radice)


def chiama_claude(ruolo: str, messaggi: list[dict]) -> str:
    if not MODELLO.startswith("claude-code/"):
        raise RuntimeError("il Revisore usa solo Claude con l'abbonamento")
    import model_gateway
    from datetime import datetime
    from pathlib import Path
    from tools import limite_claude
    attiva, fine = limite_claude.pausa_attiva(Path(__file__).resolve().parent.parent / "runs", datetime.now())
    if attiva:
        raise RuntimeError(f"revisione rimandata: limite Claude fino alle {fine:%H:%M}")
    model_gateway.configure(claude_code={"enabled": True})
    motivo = model_gateway.claude_code_ready()
    if motivo is not None:
        raise RuntimeError(motivo)
    return model_gateway.call_free_model(messaggi, project_context={"name": ruolo}, chain=[MODELLO])
