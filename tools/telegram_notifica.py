"""Manda un avviso della casa su Telegram: serve dove non c'è il Mac (Oracle, cloud).

Sul Mac di Titolare c'è già `~/.house-notify/telegram_notifica.py`, che filtra e fa i riepiloghi: se c'è, vince lui.
Qui niente filtro e niente coda: un avviso parte subito, intero, e la risposta dice la verità (0 solo se Telegram
l'ha preso). Lo chiama tools/notifica_mac.py. Uso: python -m tools.telegram_notifica invia "Titolo" "Testo"

La chiave non sta mai nel progetto: si legge dalle variabili d'ambiente TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID, che
nel cloud Titolare scrive nelle impostazioni dell'ambiente. L'indirizzo di Telegram contiene la chiave, quindi qui
non si stampa mai né l'indirizzo né il testo di un errore: solo che tipo di errore è.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Mapping

from tools import ambiente_pulito, notifica_mac, telegram_testi

CHIAVI = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
FORME = (re.compile(r"\d{5,20}:[\w-]{20,100}", re.ASCII), re.compile(r"-?\d{1,20}|@\w{3,64}", re.ASCII))
PEZZO = 3500  # Telegram accetta 4096 caratteri a messaggio: un testo più lungo parte in più messaggi
TEMPO = 8  # secondi per messaggio
PARTITO, NON_PARTITO, USO = 0, 1, 2


def chiavi(ambiente: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    """(chiave del bot, chat) dall'ambiente; None se manca qualcosa o non ha la forma giusta."""
    ambiente = os.environ if ambiente is None else ambiente
    token, chat = (ambiente.get(nome, "").strip() for nome in CHIAVI)
    return (token, chat) if FORME[0].fullmatch(token) and FORME[1].fullmatch(chat) else None


class NienteRimandi(urllib.request.HTTPRedirectHandler):
    """Se la risposta dice «vai a un altro indirizzo» non ci si va: potrebbe non essere https, e non è Telegram."""

    def redirect_request(self, *_rimando):
        return None  # così il rimando diventa un errore con il suo numero


def apri_senza_rimandi(richiesta: urllib.request.Request, timeout: float):
    return urllib.request.build_opener(NienteRimandi).open(richiesta, timeout=timeout)


def _spedisci(token: str, chat: str, testo: str, apri) -> str:
    """Un messaggio solo: «» se Telegram l'ha preso, altrimenti che errore è (mai l'indirizzo, che ha dentro la chiave)."""
    richiesta = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", method="POST",
                                       headers={"Content-Type": "application/json"},
                                       data=json.dumps({"chat_id": chat, "text": testo}).encode("utf-8"))
    try:
        with apri(richiesta, timeout=TEMPO) as risposta:
            esito = json.load(risposta)
    except urllib.error.HTTPError as errore:
        return f"Telegram ha risposto {errore.code}"
    except (OSError, ValueError, http.client.HTTPException) as errore:
        return f"Telegram non risponde ({type(errore).__name__})"
    return "" if isinstance(esito, dict) and esito.get("ok") is True else "Telegram non ha preso il messaggio"


def invia(titolo: str, testo: str, ambiente: Mapping[str, str] | None = None, apri=apri_senza_rimandi) -> str:
    """Manda l'avviso: «» se è partito tutto, altrimenti il motivo."""
    trovate = chiavi(ambiente)
    if trovate is None:
        return f"mancano le chiavi {' e '.join(CHIAVI)}, o non sono scritte bene"
    if apri is apri_senza_rimandi and notifica_mac.sotto_prova():
        return "qui girano le prove, l'avviso non parte"
    messaggio = telegram_testi.messaggio("🔔", ambiente_pulito.copri(titolo), ambiente_pulito.copri(testo))  # S33
    for inizio in range(0, len(messaggio), PEZZO):
        if motivo := _spedisci(*trovate, messaggio[inizio:inizio + PEZZO], apri):
            return motivo
    return ""


def main(argomenti: list[str]) -> int:
    if len(argomenti) != 3 or argomenti[0] != "invia":
        print('uso: python -m tools.telegram_notifica invia "Titolo" "Testo"', file=sys.stderr)
        return USO
    motivo = invia(argomenti[1], argomenti[2])
    if motivo:
        print(f"telegram: {motivo}", file=sys.stderr)
    return NON_PARTITO if motivo else PARTITO


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
