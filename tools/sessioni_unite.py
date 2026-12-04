"""Una sola voce per lavoro: se lo stesso ordine è stato ripreso o rifatto, la prova nuova sostituisce la vecchia."""

from __future__ import annotations

import re

from tools import sessioni_scartate


def chiave_lavoro(info: dict) -> tuple[str, str] | None:
    """Progetto e testo dell'ordine: due sessioni con la stessa chiave sono lo stesso lavoro.
    
    Se il testo contiene una riga con "ORDINE ORIGINALE", usa solo il testo
    che segue quella riga (esclusa la riga stessa) per calcolare la chiave.
    """
    testo = str(info.get("task") or "")
    righe = testo.split('\n')
    for i, riga in enumerate(righe):
        if 'ORDINE ORIGINALE' in riga:
            # Prende tutto il testo dopo questa riga
            testo = '\n'.join(righe[i+1:])
            break
    # Normalizza: solo lettere e cifre, primi 80 caratteri (stessa normalizzazione di oggi)
    normalizzato = ''.join(c for c in testo if c.isalnum())[:80]
    if not normalizzato:
        return None
    progetto = str(info.get("project") or "").lower()
    return progetto, normalizzato


def unisci(sessioni: list[dict]) -> list[dict]:
    """Tiene la prova più recente di ogni lavoro e ci mette dentro lo storico delle vecchie (`storico`).

    Le sessioni senza ordine scritto restano com'erano. L'ordine della lista in ingresso non cambia.
    """
    gruppi: dict[tuple[str, str], list[dict]] = {}
    for info in sessioni:
        chiave = chiave_lavoro(info)
        if chiave:
            gruppi.setdefault(chiave, []).append(info)
    sostituite: set[str] = set()
    storici: dict[str, list[dict]] = {}
    for gruppo in gruppi.values():
        if len(gruppo) < 2:
            continue
        ordinate = sorted(gruppo, key=lambda s: (s.get("last") or 0, s.get("started") or 0))
        from tools.sessione_unica import scegli
        ultima = scegli(gruppo)
        vecchie = [s for s in ordinate if s is not ultima]
        sostituite.update(v["session"] for v in vecchie)
        storici[ultima["session"]] = [
            {"session": v["session"], "status": v.get("status"), "outcome": v.get("outcome"), "last": v.get("last")}
            for v in vecchie
        ]
    out = []
    for info in sessioni:
        if info["session"] in sostituite:
            continue
        if info["session"] in storici:
            info = dict(info, storico=storici[info["session"]])
        out.append(info)
    return out
