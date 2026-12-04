"""Una sessione che non può più essere rifatta si segna «spezzata»: si vede, non sparisce."""

from __future__ import annotations

from pathlib import Path

from tools import stati_sessione


def spezza(runs_dir: Path, session: str, causa: str, adesso: str) -> dict:
    """Registra «spezzata» con la causa. NON crea sessioni: gli ordini piccoli nuovi li scrive una persona."""
    if Path(session).parts != (session,) or '..' in session:
        raise ValueError('nome sessione non valido')
    return stati_sessione.registra(runs_dir / session, "spezzata", causa, adesso)
