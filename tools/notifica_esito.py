"""Esito finale di una promozione o di un land: arriva subito su Mac e su Telegram, una volta sola.

Prima la promozione lanciata a mano dal terminale stampava e basta (6/12: nessun avviso «pubblicato in main»),
e dai land non partiva nessuna notifica. Ora ogni esito passa da tools.notifica_mac.manda, che gira l'avviso
anche allo script Telegram (filtro, coda e anti-doppioni stanno lì; il token solo in ~/.house-notify/telegram.env).
Dentro le prove non parte nulla (vedi notifica_mac). Uso: python -m tools.notifica_esito "Titolo" "Testo"
"""
from __future__ import annotations

import json
import sys

from tools import notifica_mac, telegram_testi


def manda(titolo: str, testo: str, esegui=None) -> bool:
    """Notifica Mac + Telegram: vero se è partita. Non solleva mai: un avviso perso non deve rompere chi pubblica."""
    prima, resto = telegram_testi.semplifica(titolo, testo)  # tre righe semplici, uguali su Mac e Telegram
    script = f"display notification {json.dumps(resto, ensure_ascii=False)} with title {json.dumps(prima, ensure_ascii=False)}"
    try:
        return notifica_mac.manda(["osascript", "-e", script], esegui, stdout=-3, stderr=-3, timeout=20, check=False)
    except Exception:  # noqa: BLE001 - mai bloccare la pubblicazione per un avviso
        return False


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    manda(argv[0], argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
