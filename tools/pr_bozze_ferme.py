"""PR della casa che non vanno avanti: bozze ferme con Sonar rosso (si chiudono) e PR che tolgono codice (si segnalano).

La bozza ferma si chiude solo con --esegui; la PR che toglie più codice di quanto ne aggiunge in un file
esistente non si chiude mai da sola: finisce in un elenco «da decidere» per Titolare.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone

from tools import verde_ufficiale

ORE_FERMA = 24
RIGHE_TOLTE_MINIME = 20
# B12: rosso solo con un fallimento vero. Un controllo in coda o in corso (esito vuoto, PENDING, QUEUED,
# IN_PROGRESS, EXPECTED) o un esito che non si conosce vuol dire «non lo so ancora»: la bozza non si chiude.
FALLITI = ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED")


def sonar_rosso(pr: dict, esegui=subprocess.run) -> bool:
    """Vero solo se almeno un controllo è fallito davvero; falso se nessun controllo ha finito o se la fonte non lo sa."""
    esiti = verde_ufficiale.esiti_pr(pr, esegui)
    return bool(esiti) and any(str(e or "").upper() in FALLITI for e in esiti)


def bozza_ferma(pr: dict, adesso: datetime | None = None, esegui=subprocess.run) -> str:
    """Il motivo per chiudere una bozza ferma da più di 24 ore con Sonar rosso; vuoto se non vale."""
    if not pr.get("isDraft") or not sonar_rosso(pr, esegui):
        return ""
    try:
        ultima = datetime.fromisoformat(str(pr.get("updatedAt", "")).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if (adesso or datetime.now(timezone.utc)) - ultima < timedelta(hours=ORE_FERMA):
        return ""
    return f"bozza ferma da più di {ORE_FERMA} ore con Sonar rosso"


def toglie_codice(ramo: str, cartella: str, esegui=subprocess.run) -> list[str]:
    """File esistenti dove la PR toglie molte più righe di quante ne aggiunge (aggiunte e tolte da `git diff --numstat`)."""
    esito = esegui(["git", "diff", "--numstat", f"origin/main...origin/{ramo}"], cwd=cartella,
                   capture_output=True, text=True, timeout=120)
    if esito.returncode != 0:
        return []
    trovati = []
    for riga in (esito.stdout or "").splitlines():
        parti = riga.split("\t")
        if len(parti) == 3 and parti[0].isdigit() and parti[1].isdigit():
            aggiunte, tolte = int(parti[0]), int(parti[1])
            if tolte >= RIGHE_TOLTE_MINIME and tolte > aggiunte:
                trovati.append(parti[2])
    return trovati
