"""Quali sessioni di uno stesso ordine si possono togliere, e come finiscono nel cestino (mai cancellate)."""

from __future__ import annotations

import shutil
from pathlib import Path

from tools import sessioni_unite, stati_sessione
from tools.sessione_unica import scegli, stato_di


def _gruppi(sommari: list[dict]) -> list[list[dict]]:
    gruppi: dict[tuple[str, str], list[dict]] = {}
    for info in sommari:
        chiave = sessioni_unite.chiave_lavoro(info)
        if chiave:
            gruppi.setdefault(chiave, []).append(info)
    return list(gruppi.values())


def da_togliere(sommari: list[dict]) -> list[dict]:
    """Per ogni ordine con più sessioni tiene quella di scegli() e dà le altre come {"session", "motivo"}.

    Mai la tenuta, mai una in corso, mai l'unica approvata. Sessioni senza ordine scritto non si toccano.
    """
    togliere: list[dict] = []
    for gruppo in _gruppi(sommari):
        if len(gruppo) < 2:
            continue
        tenuta = scegli(gruppo)
        approvate = [s for s in gruppo if stato_di(s) == "approvata"]
        for info in gruppo:
            stato = stato_di(info)
            if info is tenuta or stato == "in corso":
                continue
            if stato == "approvata" and len(approvate) == 1:
                continue
            togliere.append({"session": info["session"], "motivo": f"{stato}, sostituita da {tenuta['session']}"})
    return togliere


def sposta_nel_cestino(runs_dir: Path, nomi_e_motivi: list[dict], adesso: str) -> list[str]:
    """Sposta runs_dir/<sessione> in runs_dir/cestino-sessioni/<adesso>/ (adesso = AAAAMMGG), senza cancellare niente.

    Salta le cartelle che non ci sono, scrive ELENCO.txt con una riga «nome: motivo» e ritorna i nomi spostati.
    """
    cestino = runs_dir / "cestino-sessioni" / adesso
    spostate: list[str] = []
    righe: list[str] = []
    for voce in nomi_e_motivi:
        nome = voce["session"]
        origine = runs_dir / nome
        if not origine.is_dir():
            continue
        cestino.mkdir(parents=True, exist_ok=True)
        stato = stati_sessione.leggi(origine)["stato"]
        if stati_sessione.puo_passare(stato, "scartata"):
            stati_sessione.registra(origine, "scartata", voce["motivo"], adesso)
        shutil.move(str(origine), str(cestino / nome))
        spostate.append(nome)
        righe.append(f"{nome}: {voce['motivo']}")
    if righe:
        with (cestino / "ELENCO.txt").open("a", encoding="utf-8") as f:
            f.write("\n".join(righe) + "\n")
    return spostate
