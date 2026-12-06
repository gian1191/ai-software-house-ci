"""Segnalazioni Sonar che un lavoro porta in più rispetto a sviluppo, lette dalla copia pubblica.

Il Quality Gate può dire OK anche con una segnalazione nuova dentro: qui si contano una per una. Quelle già presenti
in sviluppo non bocciano un altro lavoro, altrimenti nemmeno la correzione potrebbe entrare.
"""
from __future__ import annotations

from tools import promozione_pubblica as copia
from tools import segnalazioni_voci, sonar_copertura

QUANTE = 500
MARCA = "segnalazioni nuove di Sonar"


def elenco(token: str, numero: int) -> list[segnalazioni_voci.Voce]:
    """Segnalazioni aperte e punti di sicurezza da rivedere della PR della copia."""
    aperte = sonar_copertura._chiedi(token, "issues/search", componentKeys=copia.PROGETTO,
                                     pullRequest=str(numero), resolved="false", ps=QUANTE)
    punti = sonar_copertura._chiedi(token, "hotspots/search", projectKey=copia.PROGETTO,
                                    pullRequest=str(numero), status="TO_REVIEW", ps=QUANTE)
    try:
        voci = [segnalazioni_voci.da_sonar(v, "rule") for v in aperte["issues"]]
        return voci + [segnalazioni_voci.da_sonar(v, "ruleKey") for v in punti["hotspots"]]
    except (KeyError, TypeError, ValueError) as errore:
        raise sonar_copertura.CoperturaNonLetta("Sonar ha risposto con segnalazioni che non capisco") from errore


def numero_sviluppo(token: str) -> int | None:
    """Numero della PR sviluppo verso main sulla copia, o None."""
    with sonar_copertura.su_progetto(copia.PROGETTO):
        trovata = sonar_copertura.pr_sviluppo(token)
    return int(trovata[0]) if trovata else None


def nuove(token: str, numero: int) -> list[segnalazioni_voci.Voce]:
    """Per la PR di sviluppo contano tutte; per un altro lavoro solo quelle che sviluppo non ha."""
    sviluppo = numero_sviluppo(token)
    base = elenco(token, sviluppo) if sviluppo is not None and sviluppo != numero else []
    return segnalazioni_voci.aggiunte(elenco(token, numero), base)


def motivo(token: str, numero: int) -> str | None:
    """None se il lavoro non porta niente di nuovo; altrimenti quali segnalazioni."""
    trovate = nuove(token, numero)
    if not trovate:
        return None
    return f"{len(trovate)} {MARCA}: " + "; ".join(v.testo() for v in trovate[:10])
