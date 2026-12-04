"""Una sola voce per ordine nell'elenco dell'ufficio."""

from __future__ import annotations

from tools import sessioni_scartate, sessioni_unite
from tools.sessione_unica import scegli


def elenco_pagina(sommari: list[dict], scartate: set[str] | None = None) -> list[dict]:
    """Una voce per ordine (quella di scegli()) con le altre nel campo «storico»; poi marca le scartate.

    L'ordine della lista in ingresso resta lo stesso; le sessioni senza ordine scritto restano com'erano.
    """
    gruppi: dict[tuple[str, str], list[dict]] = {}
    for info in sommari:
        chiave = sessioni_unite.chiave_lavoro(info)
        if chiave:
            gruppi.setdefault(chiave, []).append(info)
    tenute: dict[str, dict] = {}
    for gruppo in gruppi.values():
        if len(gruppo) < 2:
            continue
        tenuta = scegli(gruppo)
        altre = sorted((s for s in gruppo if s is not tenuta), key=lambda s: (s.get("last") or 0, s.get("started") or 0))
        tenute[tenuta["session"]] = dict(tenuta, storico=[
            {"session": s["session"], "status": s.get("status"), "outcome": s.get("outcome"), "last": s.get("last")}
            for s in altre
        ])
    tolte = {s["session"] for g in gruppi.values() if len(g) > 1 for s in g if s["session"] not in tenute}
    risultato = [tenute.get(info["session"], info) for info in sommari if info["session"] not in tolte]
    return sessioni_scartate.marca(risultato, scartate)
