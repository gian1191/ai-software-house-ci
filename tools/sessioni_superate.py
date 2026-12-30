"""Quali sessioni non approvate o in errore sono superate: si possono mettere nel cestino."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from tools import sessione_unica_togli, stati_sessione
from tools.sessione_unica import stato_di
from tools import doppione_contenuto
from tools.percorsi_ordini import cartella_ordini
from tools.ramo_base import riferimento

PREFISSO = "ai-house/"
STATI_DA_TENERE = ("in corso", "da rifare", "spezzata")
TAGLIATO = "[… tagliato …]"  # visual_office lo scrive in fondo a un testo troppo lungo: quel testo non è intero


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


def _unirlo_non_cambia_niente(ramo: str, esegui, base: str) -> bool:
    """True se unire il ramo lascerebbe il ramo base identico: il lavoro è arrivato con un'altra PR.

    Confronta il contenuto di tutti i file, non i nomi dei soli file nuovi. Con un conflitto o un errore: no."""
    unione = esegui(["git", "merge-tree", "--write-tree", base, ramo], capture_output=True, text=True)
    if unione.returncode != 0 or not unione.stdout.strip():
        return False
    albero = esegui(["git", "rev-parse", base + "^{tree}"], capture_output=True, text=True)
    return albero.returncode == 0 and unione.stdout.splitlines()[0].strip() == albero.stdout.strip()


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

    Quattro prove, ne basta una: tutti i suoi commit sono in main (git cherry), oppure GitHub ha già unito una PR con
    lo stesso ultimo commit del ramo (unione in squash: cherry non la riconosce), oppure unire il ramo
    non cambierebbe nessun file (rifatto con un'altra PR), oppure ogni modulo nuovo ha già un gemello
    con un altro nome (tools/doppione_contenuto.py). Nel dubbio False.
    """
    base = base or riferimento()
    ramo = PREFISSO + sessione
    risposta = esegui(["git", "cherry", base, ramo], capture_output=True, text=True)
    if risposta.returncode != 0:
        return False
    if not any(riga.startswith("+") for riga in risposta.stdout.splitlines()):
        return True
    return _pr_unita_con_lo_stesso_ramo(ramo, esegui) or _unirlo_non_cambia_niente(ramo, esegui, base) or _file_nuovi_con_gemello(ramo, esegui, base)


def _testi_interi(runs_dir: Path, sessione: str) -> frozenset[str]:
    """I testi interi degli ordini della sessione (dal suo events.jsonl), con sole lettere e cifre; vuoto se non si sanno.

    Il sommario non basta: porta solo la prima frase, uguale in molti ordini."""
    testi = set()
    try:
        with (runs_dir / sessione / "events.jsonl").open(encoding="utf-8", errors="replace") as righe:
            for riga in righe:
                if '"session_start"' not in riga:
                    continue
                try:
                    evento = json.loads(riga)
                except ValueError:
                    return frozenset()
                testo = evento.get("detail") if isinstance(evento, dict) and evento.get("phase") == "session_start" else None
                if not testo:
                    continue
                if str(testo).endswith(TAGLIATO):
                    return frozenset()
                # un rifacimento porta sotto questa riga il testo dell'ordine di prima (come in sessioni_unite)
                testa, segno, resto = str(testo).partition("ORDINE ORIGINALE")
                intero = resto.partition("\n")[2] if segno else testa
                testi.add("".join(c for c in intero if c.isalnum()))
    except OSError:
        return frozenset()
    return frozenset(testi - {""})


def _stesso_ordine_davvero(sommari: list[dict], runs_dir: Path | None) -> list[list[dict]]:
    """Le sessioni divise per ordine vero: stesso file d'ordine, oppure stesso testo intero.

    Si guarda solo dove la prima frase è uguale. Una sessione di cui non si sa né l'uno né l'altro resta da sola."""
    simili = [g for g in sessione_unica_togli._gruppi(sommari) if len(g) > 1]
    if runs_dir is None or not simili:
        return []
    from tools.pulizia_sessioni_archivia import ordini_per_sessione  # qui: quel modulo importa questo
    ordini = ordini_per_sessione(cartella_ordini(runs_dir))
    divisi: list[list[dict]] = []
    for gruppo in simili:
        parti: list[tuple[set, list[dict]]] = []
        for info in gruppo:
            segni: set = {("file", ordini[info["session"]])} if ordini.get(info["session"]) else set()
            testi = _testi_interi(runs_dir, info["session"])
            segni |= {("testo", testi)} if testi else set()
            uguali = [p for p in parti if p[0] & segni]
            parti = [p for p in parti if not p[0] & segni]
            parti.append((segni.union(*(p[0] for p in uguali)), [s for p in uguali for s in p[1]] + [info]))
        divisi += [sessioni for _segni, sessioni in parti]
    return divisi


def superate(
    sommari: list[dict],
    in_main: Callable[[str], bool],
    sostituite: Iterable[str] = (),
    runs_dir: Path | None = None,
) -> list[dict]:
    """Elenco di {"session", "motivo"} delle sessioni superate. Mai una in corso, mai una approvata.

    Superata se: (a) lo stesso ordine ha una sessione più nuova o approvata (da_togliere); è lo stesso ordine
    solo se lo dicono il nome del file o il testo intero, letti in runs_dir: senza runs_dir nel dubbio no,
    (b) il suo codice è già in main (in_main), (c) il suo nome è tra le `sostituite` (ordine rifatto in uno nuovo).
    Se runs_dir è dato, una sessione con stato «in corso», «da rifare» o «spezzata» nel suo file di stato non è mai superata.
    """
    voci = {v["session"]: v for gruppo in _stesso_ordine_davvero(sommari, runs_dir)
            for v in sessione_unica_togli.da_togliere(gruppo)}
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
