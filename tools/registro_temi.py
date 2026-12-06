"""Registro dei temi di lavoro: chi sta facendo cosa, per avvisare PRIMA che due lavori si sovrappongano.

`session_sync.sh start <tema> [file...]` scrive qui il nome del thread (variabile THREAD_TITOLO) e i file che il
tema pensa di toccare. `tools.sovrapposizioni` li usa insieme ai file già modificati nei worktree, così il
conflitto si vede all'inizio e non al momento del land. Il registro sta in runs/temi/<tema>.json (fuori da git).
Uso: python -m tools.registro_temi scrivi <tema> [file...]   |   python -m tools.registro_temi chi <tema>
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

_QUI = Path(__file__).resolve().parent.parent
RADICE = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
TEMA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
GIORNI = 3


def percorso(tema: str, radice: Path = RADICE) -> Path:
    if not TEMA.fullmatch(tema):
        raise ValueError(f"tema non valido: {tema!r}")
    return Path(radice) / "runs" / "temi" / f"{tema}.json"


def scrivi(tema: str, thread: str = "", file: list[str] | None = None, radice: Path = RADICE, adesso: float | None = None) -> Path:
    voce = percorso(tema, radice)
    voce.parent.mkdir(parents=True, exist_ok=True)
    dati = {"tema": tema, "thread": thread.strip()[:120], "file": sorted(set(file or [])),
            "quando": time.time() if adesso is None else adesso}
    voce.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
    return voce


def leggi(tema: str, radice: Path = RADICE, adesso: float | None = None) -> dict | None:
    """La voce del tema, o None se manca, è rovinata o è più vecchia di tre giorni (lavoro abbandonato)."""
    try:
        dati = json.loads(percorso(tema, radice).read_text(encoding="utf-8"))
        vecchia = (time.time() if adesso is None else adesso) - float(dati["quando"]) > GIORNI * 86400
        return None if vecchia or not isinstance(dati["file"], list) else dati
    except (OSError, ValueError, KeyError, TypeError):
        return None


def dichiarati(radice: Path = RADICE, adesso: float | None = None) -> dict[str, set[str]]:
    """{tema: file dichiarati} per tutti i temi in registro ancora freschi."""
    trovati = {}
    for voce in sorted((Path(radice) / "runs" / "temi").glob("*.json")):
        dati = leggi(voce.stem, radice, adesso)
        if dati and dati["file"]:
            trovati[voce.stem] = set(dati["file"])
    return trovati


def chi(tema: str, radice: Path = RADICE) -> str:
    """Frase breve su chi lavora al tema: «tema x (thread «Nomi chiari»)» oppure solo «tema x»."""
    dati = leggi(tema, radice)
    return f"tema {tema} (thread «{dati['thread']}»)" if dati and dati.get("thread") else f"tema {tema}"


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "scrivi":
        import os
        scrivi(argv[1], os.environ.get("THREAD_TITOLO", ""), argv[2:])
        return 0
    if len(argv) == 2 and argv[0] == "chi":
        print(chi(argv[1]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
