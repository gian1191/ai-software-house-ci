"""Modo ombra: per una modifica calcola quali prove mirate si lancerebbero, senza lanciarle."""

from __future__ import annotations

from pathlib import Path

from tools import land_senza_rifare, test_mirati

CARTELLA_TEST = "tests"


def _file_condiviso(cambiati: list[str]) -> str | None:
    """Il primo file cambiato che obbliga alla suite intera, oppure None."""
    for nome in cambiati:
        if nome in land_senza_rifare.FILE_CONDIVISI or nome.startswith(land_senza_rifare.CARTELLE_CONDIVISE):
            return nome
    return None


def _esito(moduli: list[str], suite_intera: bool, motivo: str) -> dict:
    return {"moduli": moduli, "suite_intera": suite_intera, "motivo": motivo}


def ombra(base: str, worktree: Path) -> dict:
    """Ritorna {"moduli": [...], "suite_intera": bool, "motivo": str}. Non solleva eccezioni, non lancia prove."""
    try:
        cambiati = test_mirati.file_cambiati(Path(worktree), base)
        if not cambiati:
            return _esito([], True, "non calcolabile")
        condiviso = _file_condiviso(cambiati)
        if condiviso:
            return _esito([], True, f"file condiviso {condiviso}")
        moduli = test_mirati.moduli_di_test(Path(worktree), CARTELLA_TEST, cambiati)
    except (ValueError, OSError):
        return _esito([], True, "non calcolabile")
    if not moduli:
        return _esito([], True, "file senza test")
    return _esito(moduli, False, "")
