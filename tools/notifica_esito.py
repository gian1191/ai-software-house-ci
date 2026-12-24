"""Esito finale di una promozione o di un land: arriva subito su Mac e su Telegram, una volta sola.

Prima la promozione lanciata a mano dal terminale stampava e basta (6/12: nessun avviso «pubblicato in main»),
e dai land non partiva nessuna notifica. Ora ogni esito passa da tools.notifica_mac.manda, che gira l'avviso
anche allo script Telegram (filtro, coda e anti-doppioni stanno lì; il token solo in ~/.house-notify/telegram.env).
Dentro le prove non parte nulla (vedi notifica_mac). Uso: python -m tools.notifica_esito "Titolo" "Testo"
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from tools import notifica_mac, telegram_testi

SILENZIO = 7 * 24 * 3600  # una causa che non si vede da sette giorni, se torna, è un fatto nuovo


def manda(titolo: str, testo: str, esegui=None) -> bool:
    """Notifica Mac + Telegram: vero se è partita. Non solleva mai: un avviso perso non deve rompere chi pubblica."""
    prima, resto = telegram_testi.semplifica(titolo, testo)  # tre righe semplici, uguali su Mac e Telegram
    script = f"display notification {json.dumps(resto, ensure_ascii=False)} with title {json.dumps(prima, ensure_ascii=False)}"
    try:
        return notifica_mac.manda(["osascript", "-e", script], esegui, stdout=-3, stderr=-3, timeout=20, check=False)
    except Exception:  # noqa: BLE001 - mai bloccare la pubblicazione per un avviso
        return False


def _cause_dette(registro: Path) -> dict[str, float]:
    """Le cause già dette con l'ultima volta che si sono viste; un foglio che manca o è rovinato vale vuoto."""
    try:
        dati = json.loads(registro.read_text(encoding="utf-8"))
        return {str(causa): float(quando) for causa, quando in dati.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def manda_una_volta(causa: str, titolo: str, testo: str, registro: Path, adesso: float | None = None, invia=None) -> bool:
    """Come `manda`, ma una volta sola per la stessa causa: vero se l'avviso è partito adesso.

    Finché la causa si rivede resta zitto; se sparisce per sette giorni e poi torna, avvisa di nuovo. Un avviso che non
    parte non conta come detto: si riprova la volta dopo. Non solleva mai, come `manda`."""
    adesso = time.time() if adesso is None else adesso
    dette = {c: quando for c, quando in _cause_dette(registro).items() if adesso - quando <= SILENZIO}
    nuova = causa not in dette
    if nuova and not (invia or manda)(titolo, testo):
        return False
    try:
        registro.parent.mkdir(parents=True, exist_ok=True)
        provvisorio = registro.with_name(f"{registro.name}.{os.getpid()}")
        provvisorio.write_text(json.dumps({**dette, causa: adesso}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        provvisorio.replace(registro)
    except OSError:
        pass  # senza foglio l'avviso si ripete: meglio due volte che mai
    return nuova


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    manda(argv[0], argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
