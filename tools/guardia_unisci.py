"""Guarda se lo script che unisce da solo è vivo. Se non lo è manda UN avviso, senza Claude (ordine O37).

    python -m tools.guardia_unisci    # un'occhiata; la lancia ogni 10 minuti il suo servizio

È un servizio a parte: se si rompe lo script delle unioni (tools/unisci_pronte.py) questo va avanti. Avvisa se per un'ora non
è finito nessun giro, o se tre giri di fila sono andati male. L'avviso è uno solo: ne può partire un altro soltanto dopo che
lo script è tornato a posto. Se Telegram non lo prende si riprova. Il tempo in cui il computer dormiva non conta.
Non riaccende e non unisce: a far ripartire lo script ci pensa già il gestore dei servizi, ogni 10 minuti.
"""
from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tools import checklist_lavori, sistema, unisci_pronte
from tools.allinea_copia import leggi_json, scrivi_json

REGISTRO = "ai-software-house-guardia-unisci.json"
TROPPO = 3600  # secondi senza un giro finito
FALLITI = 3
DORMIVA = 30 * 60  # secondi fra due occhiate: di più vuol dire che il computer era spento o dormiva


def che_cosa_non_va(battito: dict[str, Any], sveglio_da: float, adesso: float) -> str | None:
    if int(battito.get("falliti") or 0) >= FALLITI:
        return f"{battito['falliti']} giri di fila sono andati male"
    if adesso - max(float(battito.get("finito") or 0), sveglio_da) > TROPPO:
        return "da più di un'ora non finisce nessun giro"
    return None


def occhiata(registri: Path, adesso: float, manda: Callable[[str], bool] = checklist_lavori.su_telegram) -> str:
    """Una riga per il registro."""
    ricordo = leggi_json(registri / REGISTRO)
    sveglio_da, avvisato = ricordo.get("sveglio_da", adesso), bool(ricordo.get("avvisato"))
    if adesso - ricordo.get("ultima", adesso) > DORMIVA:
        sveglio_da = adesso
    motivo = che_cosa_non_va(leggi_json(registri / unisci_pronte.BATTITO), sveglio_da, adesso)
    if motivo and not avvisato:
        avvisato = manda(f"Lo script che unisce i lavori pronti è fermo: {motivo}.\nI lavori restano dove sono, non si perde niente.\n"
                         "Tu: scrivi a Claude «guarda le unioni da sole».")
        riga = f"{motivo}: " + ("avviso mandato." if avvisato else "Telegram non ha preso l'avviso, riprovo.")
    else:
        riga = f"{motivo}: già detto." if motivo else "Tutto a posto."
    scrivi_json(registri / REGISTRO, {"ultima": adesso, "sveglio_da": sveglio_da, "avvisato": bool(motivo) and avvisato})
    return riga


def main(argv: list[str] | None = None, registri: Path | None = None) -> int:
    if sys.argv[1:] if argv is None else argv:
        print(__doc__, file=sys.stderr)
        return 2
    fermo = unisci_pronte.perche_non_qui()
    riga = f"NON FATTO: {fermo}." if fermo else occhiata(registri or sistema.cartella_registri(), time.time())
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {riga}")
    return 1 if fermo else 0


if __name__ == "__main__":
    sys.exit(main())
