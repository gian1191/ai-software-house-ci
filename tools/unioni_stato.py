"""Stato del giro di unione in main, per l'ufficio: libero, in attesa, sta unendo, fermo."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import TypedDict


CARTELLA = Path("runs") / "cotti-ordini"


class StatoUnioni(TypedDict):
    """Struttura del risultato di leggi_unioni."""
    stato: str
    frase: str
    pr: str
    motivo: str
    ultime_righe: list[str]
    ultima_unita: str


def _leggi(percorso: Path) -> str:
    try:
        return percorso.read_text(encoding="utf-8")
    except OSError:
        return ""


def _ultime_righe(testo: str, quante: int = 5) -> list[str]:
    righe = [r.strip() for r in testo.splitlines() if r.strip()]
    return righe[-quante:]


def _ultima_pr_unita(radice: Path) -> str:
    """Titolo dell'ultima unione fatta in main, o stringa vuota se non si riesce a leggerla."""
    try:
        r = subprocess.run(
            ["git", "log", "-1", "--format=%s", "--grep=^Unione PR"],
            cwd=radice, capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip()[:200]


def leggi_unioni(radice) -> StatoUnioni:
    """Dà {'stato', 'frase', 'pr', 'motivo', 'ultime_righe', 'ultima_unita'}.

    stato: 'fermo' | 'unisce' | 'attesa' | 'libero' | 'sconosciuto'.
    """
    radice = Path(radice)
    cartella = radice / CARTELLA
    stop = _leggi(cartella / "STOP-UNIONI.txt").strip()
    land = _leggi(cartella / "STATO-LAND.txt")
    esito: StatoUnioni = {
        "stato": "sconosciuto",
        "frase": "Non so ancora cosa fa il giro di unione.",
        "pr": "",
        "motivo": "",
        "ultime_righe": _ultime_righe(_leggi(cartella / "unioni-automatiche.log")),
        "ultima_unita": _ultima_pr_unita(radice),
    }
    if stop:
        motivo = stop.splitlines()[0][:300]
        esito["stato"] = "fermo"
        esito["motivo"] = motivo
        esito["frase"] = "Fermo: " + motivo
        return esito
    if not land.strip():
        return esito
    attese = re.search(r"In attesa del blocco:\s*(\d+)", land)
    in_coda = int(attese.group(1)) if attese else 0
    if "OCCUPATO" in land:
        pr = re.search(r"\bpr-?(\d+)", land)
        esito["stato"] = "unisce"
        esito["pr"] = pr.group(1) if pr else ""
        esito["frase"] = f"Sta unendo la PR {esito['pr']}." if esito["pr"] else "Sta unendo in main."
    elif in_coda > 0:
        esito["stato"] = "attesa"
        esito["frase"] = f"In attesa: {in_coda} unioni in coda."
    elif "LIBERO" in land:
        esito["stato"] = "libero"
        esito["frase"] = "Libero: nessuno sta unendo in main."
    return esito
