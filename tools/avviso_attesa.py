"""Avviso breve (3 righe) quando un lavoro aspetta un altro: Mac e Telegram, una volta sola per ogni attesa.

Riga 1: chi aspetta. Riga 2: chi o che cosa sta aspettando e perché. Riga 3: cosa succede da solo (o cosa fare).
Passa da tools.notifica_esito (Mac + Telegram, niente dentro le prove). Lo stesso avviso non si ripete prima di
30 minuti: lo ricorda runs/blocchi/avvisi.json. Non solleva mai e non costa token: lo chiamano gli script.
Uso: python -m tools.avviso_attesa <chiave> "<chi aspetta>" "<chi/che cosa aspetta>" "<cosa succede dopo>"
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from tools import notifica_esito

_QUI = Path(__file__).resolve().parent.parent
RADICE = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
PAUSA = 30 * 60
TITOLO = "Casa: un lavoro aspetta"


def testo(chi: str, cosa: str, dopo: str) -> str:
    return "\n".join([f"{chi} aspetta.", f"Aspetta: {cosa}.", dopo])


def da_mandare(chiave: str, radice: Path = RADICE, adesso: float | None = None) -> bool:
    """Vero se per questa attesa non è già partito un avviso da meno di 30 minuti; lo segna come mandato."""
    adesso = time.time() if adesso is None else adesso
    file = Path(radice) / "runs" / "blocchi" / "avvisi.json"
    try:
        visti = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        visti = {}
    if not isinstance(visti, dict) or adesso - float(visti.get(chiave, 0) or 0) < PAUSA:
        return False
    visti = {k: v for k, v in visti.items() if isinstance(v, (int, float)) and adesso - v < 86400}
    visti[chiave] = adesso
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(visti), encoding="utf-8")
    except OSError:
        pass
    return True


def avvisa(chiave: str, chi: str, cosa: str, dopo: str, radice: Path = RADICE, manda=notifica_esito.manda) -> bool:
    try:
        if not da_mandare(chiave, radice):
            return False
        manda(TITOLO, testo(chi, cosa, dopo))
        return True
    except Exception:  # noqa: BLE001 - un avviso perso non deve fermare chi pubblica
        return False


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    avvisa(argv[0], argv[1], argv[2], argv[3])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
