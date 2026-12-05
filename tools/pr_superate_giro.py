"""Giro delle PR superate: le elenca e, solo se richiesto, le chiude. Senza richiesta non chiude niente."""

from __future__ import annotations

import subprocess

from tools import pr_bozze_ferme, pr_bozze_superate, pr_chiudi, pr_superate


def elenca(elenco_pr: list[dict], cartella: str, esegui=subprocess.run, rilavorazioni: dict[int, str] | None = None) -> list[tuple[int, str, str]]:
    """(numero, ramo, motivo) di ogni PR della casa che si può chiudere."""
    trovate = []
    for pr in elenco_pr:
        ramo = str(pr.get("headRefName", ""))
        if not ramo.startswith(pr_chiudi.PREFISSO) or pr_bozze_superate.esclusa(pr):
            continue
        if pr_superate.contenuto_in_main(ramo, cartella, esegui):
            motivo = "il suo lavoro è già in main"
        else:
            altra = pr_superate.sostituita_da(pr, elenco_pr)
            motivo = f"sostituita dalla PR {altra}" if altra else pr_bozze_superate.bozza_superata(pr, cartella, esegui)
            motivo = motivo or pr_bozze_ferme.bozza_ferma(pr, esegui=esegui)
            motivo = motivo or (rilavorazioni or {}).get(pr["number"], "")
        if motivo:
            trovate.append((pr["number"], ramo, motivo))
    return trovate


def giro(elenco_pr: list[dict], cartella: str, chiudere: bool = False, esegui=subprocess.run,
         rilavorazioni: dict[int, str] | None = None) -> list[str]:
    """Una riga per PR superata. Con chiudere=False dice solo cosa chiuderebbe."""
    righe = []
    for numero, ramo, motivo in elenca(elenco_pr, cartella, esegui, rilavorazioni):
        if chiudere:
            righe.append(pr_chiudi.chiudi(numero, ramo, motivo, esegui)[1])
        else:
            righe.append(f"PR {numero} ({ramo}) si può chiudere: {motivo}")
    for pr in elenco_pr:  # mai chiuse da sole: le decide Titolare
        ramo = str(pr.get("headRefName", ""))
        if ramo.startswith(pr_chiudi.PREFISSO) and (file := pr_bozze_ferme.toglie_codice(ramo, cartella, esegui)):
            righe.append(f"PR {pr['number']} ({ramo}) da decidere: toglie più codice di quanto ne aggiunge in {', '.join(file)}")
    return righe or ["nessuna PR superata"]
