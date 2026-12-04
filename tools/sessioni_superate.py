"""Quali sessioni non approvate o in errore sono superate: si possono mettere nel cestino."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from tools import sessione_unica_togli, stati_sessione
from tools.sessione_unica import stato_di
from tools import doppione_contenuto
from tools.ramo_base import riferimento

PREFISSO = "ai-house/"
STATI_DA_TENERE = ("in corso", "da rifare", "spezzata")


def da_tenere(runs_dir: Path | None, sessione: str) -> bool:
    """True se il file di stato della sessione dice che è ancora viva o va riscritta (senza file: no)."""
    if runs_dir is None:
        return False
    cartella = runs_dir / sessione
    if not (cartella / stati_sessione.NOME_FILE).is_file():
        return False
    return stati_sessione.leggi(cartella)["stato"] in STATI_DA_TENERE


def _pr_unita_con_lo_stesso_ramo(ramo: str, esegui) -> bool:
    """True se GitHub ha una PR unita (anche in squash) il cui ultimo commit è quello del ramo di oggi."""
    punta = esegui(["git", "rev-parse", ramo], capture_output=True, text=True)
    unite = esegui(["gh", "pr", "list", "--head", ramo, "--state", "merged", "--json", "headRefOid"],
                   capture_output=True, text=True)
    if punta.returncode != 0 or unite.returncode != 0:
        return False
    try:
        elenco = json.loads(unite.stdout or "[]")
    except ValueError:
        return False
    sha = punta.stdout.strip()
    return bool(sha) and any(isinstance(v, dict) and v.get("headRefOid") == sha for v in elenco)


def _file_nuovi_gia_in_main(ramo: str, esegui, base: str) -> bool:
    """True se il ramo ha aggiunto dei file e tutti esistono già in main (lavoro arrivato con un'altra PR)."""
    diff = esegui(["git", "diff", "--name-status", f"{base}...{ramo}"], capture_output=True, text=True)
    if diff.returncode != 0:
        return False
    nuovi = [r.split("\t", 1)[1] for r in diff.stdout.splitlines() if r.startswith("A\t")]
    return bool(nuovi) and all(
        esegui(["git", "cat-file", "-e", f"{base}:{f}"], capture_output=True, text=True).returncode == 0 for f in nuovi
    )


def _testo_da(esegui, base: str, percorso: str) -> str:
    esito = esegui(["git", "show", f"{base}:{percorso}"], capture_output=True, text=True)
    return esito.stdout if esito.returncode == 0 else ""


def _file_nuovi_con_gemello(ramo: str, esegui, base: str) -> bool:
    """True se ogni modulo Python che il ramo porta e il ramo base non ha (nuovo, o tolto o rinominato da lui) ha un gemello nel ramo base (stesso lavoro, nome diverso).

    I test nuovi non contano; serve almeno un modulo e tutti devono avere il gemello. Nel dubbio False."""
    diff = esegui(["git", "diff", "--name-status", f"{base}...{ramo}"], capture_output=True, text=True)
    if diff.returncode != 0:
        return False
    nuovi = [r.split("\t", 1)[1] for r in diff.stdout.splitlines() if r[:2] in ("A\t", "M\t") and not _testo_da(esegui, base, r.split("\t", 1)[1])]
    moduli = [f for f in nuovi if f.startswith("tools/") and f.endswith(".py") and f.count("/") == 1]
    if not moduli or len(moduli) != len([f for f in nuovi if not f.startswith("tests/")]):
        return False
    elenco = esegui(["git", "ls-tree", "--name-only", base, "tools/"], capture_output=True, text=True)
    esistenti = {f: _testo_da(esegui, base, f) for f in elenco.stdout.split() if f.endswith(".py") and f not in moduli}
    return all(doppione_contenuto.gemello(_testo_da(esegui, ramo, f), esistenti) for f in moduli)


def in_main_git(sessione: str, esegui=subprocess.run, base: str | None = None) -> bool:
    """True se il lavoro del ramo della sessione è già in main.

    Tre prove: tutti i suoi commit sono in main (git cherry), oppure GitHub ha già unito una PR con
    lo stesso ultimo commit del ramo (unione in squash: cherry non la riconosce), oppure i file che il
    ramo aggiunge esistono già in main (rifatti con un'altra PR), oppure ogni modulo nuovo ha già un gemello
    con un altro nome (tools/doppione_contenuto.py). Nel dubbio False.
    """
    base = base or riferimento()
    ramo = PREFISSO + sessione
    risposta = esegui(["git", "cherry", base, ramo], capture_output=True, text=True)
    if risposta.returncode != 0:
        return False
    if not any(riga.startswith("+") for riga in risposta.stdout.splitlines()):
        return True
    return _pr_unita_con_lo_stesso_ramo(ramo, esegui) or _file_nuovi_gia_in_main(ramo, esegui, base) or _file_nuovi_con_gemello(ramo, esegui, base)


def superate(
    sommari: list[dict],
    in_main: Callable[[str], bool],
    sostituite: Iterable[str] = (),
    runs_dir: Path | None = None,
) -> list[dict]:
    """Elenco di {"session", "motivo"} delle sessioni superate. Mai una in corso, mai una approvata.

    Superata se: (a) lo stesso ordine ha una sessione più nuova o approvata (da_togliere),
    (b) il suo codice è già in main (in_main), (c) il suo nome è tra le `sostituite` (ordine rifatto in uno nuovo).
    Se runs_dir è dato, una sessione con stato «in corso», «da rifare» o «spezzata» nel suo file di stato non è mai superata.
    """
    voci = {v["session"]: v for v in sessione_unica_togli.da_togliere(sommari)}
    nuove = set(sostituite)
    for info in sommari:
        nome = info["session"]
        if nome in voci or stato_di(info) != "non approvata":
            continue
        if nome in nuove:
            voci[nome] = {"session": nome, "motivo": "non approvata, ordine sostituito da uno nuovo"}
        elif in_main(nome):
            voci[nome] = {"session": nome, "motivo": "non approvata, il suo codice è già in main"}
    return [v for v in voci.values() if not da_tenere(runs_dir, v["session"])]
