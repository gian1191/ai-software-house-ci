"""«Approvata» vuol dire approvata dalla casa: qui si legge se il lavoro è poi stato pubblicato (sola lettura)."""
from __future__ import annotations

import re
from pathlib import Path

from tools.percorsi_ordini import cartella_ordini

REGISTRO = "allinea-pr-stato.txt"
PRIMA = 40  # quante righe sopra il rifiuto si guardano per trovarne il motivo
SEGNI_MOTIVO = ("SONAR BLOCCA", "NON superat", "Revisione NON approvata", "ERRORE:")
_NUMERO = re.compile(r"/pull/(\d+)$")


def _motivo(righe: list[str], fine: int) -> str:
    for riga in righe[max(0, fine - PRIMA):fine]:
        if any(segno in riga for segno in SEGNI_MOTIVO):
            return riga.strip()[:200]
    return "la pubblicazione non è riuscita"


def _esito(numero: str, righe: list[str], posto: int) -> str | None:
    riga = righe[posto]
    if re.search(rf"\bPR {numero} unita\b", riga) or re.search(rf"\bPR {numero} \([^)]*\): chiudi\b", riga):
        return "pubblicata"
    if re.search(rf"SALTATA: land PR {numero}\b", riga):
        return f"approvata ma non pubblicata: {_motivo(righe, posto)}"
    if re.search(rf"SALTATA: Revisore non ha approvato PR {numero}\b", riga):
        return "approvata ma non pubblicata: il Revisore non l'ha approvata"
    if re.search(rf"SALTATA: (merge )?PR {numero}\b", riga):
        return f"approvata ma non pubblicata: {riga.split('SALTATA: ', 1)[1].strip()[:200]}"
    if re.search(rf"PR {numero} bloccata da Sonar\b", riga):
        return "approvata ma non pubblicata: bloccata da Sonar"
    return None


def etichetta(pr_url: str | None, righe: list[str]) -> str | None:
    """Cosa è successo dopo l'approvazione alla richiesta `pr_url`; None se non c'è una richiesta."""
    trovato = _NUMERO.search(pr_url or "")
    if not trovato:
        return None
    for posto in range(len(righe) - 1, -1, -1):
        if (esito := _esito(trovato[1], righe, posto)) is not None:
            return esito
    return "approvata, non ancora pubblicata"


def annota(sessioni: list[dict], runs_dir: Path) -> list[dict]:
    """Aggiunge «pubblicazione» alle schede approvate; senza registro non dice niente."""
    registro = cartella_ordini(runs_dir) / REGISTRO
    if not registro.is_file():
        return sessioni
    righe = registro.read_text(encoding="utf-8", errors="replace").splitlines()
    for scheda in sessioni:
        if scheda.get("status") == "approvata" and (testo := etichetta(scheda.get("pr_url"), righe)):
            scheda["pubblicazione"] = testo
    return sessioni
