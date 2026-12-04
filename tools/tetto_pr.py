"""Tetto alle PR aperte: con il tetto raggiunto non si apre un'altra PR (casa e Claude).

Contano tutte le PR aperte, anche quelle messe da parte. Unica eccezione: la promozione sviluppo → main.
"""

from __future__ import annotations

from pathlib import Path

TETTO_PREDEFINITO = 5
FILE_TETTO = "tetto-pr.txt"


def leggi_tetto(cartella: Path) -> int:
    """Il numero scritto in <cartella>/tetto-pr.txt; se manca o non è un numero positivo vale 5."""
    try:
        valore = int((Path(cartella) / FILE_TETTO).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return TETTO_PREDEFINITO
    return valore if valore > 0 else TETTO_PREDEFINITO


def e_promozione(ramo: str, base: str) -> bool:
    """Vero per la PR di promozione sviluppo → main, che non occupa posti."""
    return ramo == "sviluppo" and base == "main"


def pieno(aperte: int, tetto: int | None = None) -> bool:
    """Vero se non c'è più posto per un'altra PR."""
    return aperte >= (TETTO_PREDEFINITO if tetto is None else tetto)


def motivo_repo(repo, tetto: int) -> str | None:
    """Perché sul repository (PyGithub) non si apre un'altra PR; None se c'è posto o GitHub non risponde."""
    try:
        aperte = sum(1 for pr in repo.get_pulls(state="open") if not e_promozione(pr.head.ref, pr.base.ref))
    except Exception:  # noqa: BLE001 - nel dubbio non si ferma il lavoro
        return None
    return f"{aperte} PR già aperte (tetto {tetto}): prima se ne chiude una" if pieno(aperte, tetto) else None
