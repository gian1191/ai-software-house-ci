"""Pulizia dei rami locali ai/* e ai-house/* già nel ramo base (sviluppo o main) (senza ramo remoto).

La pulizia automatica guarda solo i rami origin/*: quando GitHub cancella il ramo
all'unione, il ramo locale (e la sua cartella di lavoro) restavano per sempre.
Qui si toglie solo ciò che è sicuro: ramo coperto dal ramo base, nessuna sessione
viva, cartella pulita, mai la cartella in uso, mai un ramo appena nato (C93: a zero commit
sembra «già unito», ma è la cartella di una sessione che sta ancora leggendo l'ordine).
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from tools import sessione_attiva
from tools.ramo_base import riferimento

PREFISSI = ("ai/", "ai-house/")
# Rami dei thread: si toccano solo se GitHub conferma la PR unita con lo stesso ultimo commit.
PREFISSI_PR = PREFISSI + ("claude/",)
ORE_GIOVANE = 24  # un ramo a zero commit più giovane di così è di una sessione appena partita: non si tocca


def _git(args: list[str], cartella: Path, esegui=subprocess.run):
    return esegui(["git", *args], cwd=str(cartella), capture_output=True, text=True, timeout=120)


def _worktree_per_ramo(cartella: Path, esegui) -> dict[str, str]:
    esito = _git(["worktree", "list", "--porcelain"], cartella, esegui)
    mappa: dict[str, str] = {}
    percorso = ""
    for riga in (esito.stdout or "").splitlines():
        if riga.startswith("worktree "):
            percorso = riga[9:]
        elif riga.startswith("branch refs/heads/"):
            mappa[riga[18:]] = percorso
    return mappa


def _sessione_viva(ramo: str, esegui) -> bool:
    nome = ramo.split("/")[-1]
    esito = esegui(["ps", "aux"], capture_output=True, text=True, timeout=30)
    return (esito.returncode == 0 and nome in (esito.stdout or "")) or sessione_attiva.eventi_recenti(nome)


def _in_main(ramo: str, cartella: Path, esegui) -> str | None:
    """'unito' se il ramo è antenato di origin/main, 'squash' se unirlo non cambierebbe nulla, altrimenti None."""
    if _git(["merge-base", "--is-ancestor", ramo, riferimento()], cartella, esegui).returncode == 0:
        return "unito"
    unione = _git(["merge-tree", "--write-tree", riferimento(), ramo], cartella, esegui)
    if unione.returncode != 0 or not unione.stdout.strip():
        return None  # conflitto o errore: meglio non toccare
    albero = _git(["rev-parse", riferimento() + "^{tree}"], cartella, esegui).stdout.strip()
    if albero and unione.stdout.splitlines()[0].strip() == albero:
        return "squash"
    return None


def _pr_unita(ramo: str, cartella: Path, esegui) -> bool:
    """Ramo con remoto sparito e PR unita da GitHub con il suo stesso ultimo commit: il lavoro è già nel ramo base."""
    info = _git(["for-each-ref", "--format=%(upstream:track)|%(objectname)", f"refs/heads/{ramo}"], cartella, esegui)
    tracciamento, _, punta = (info.stdout or "").strip().partition("|")
    if info.returncode != 0 or "gone" not in tracciamento or not punta:
        return False
    try:
        pr = esegui(["gh", "pr", "list", "--head", ramo, "--state", "merged", "--json", "headRefOid"],
                    cwd=str(cartella), capture_output=True, text=True, timeout=60)
        return pr.returncode == 0 and any(x.get("headRefOid") == punta for x in json.loads(pr.stdout or "[]"))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def _pr_unita_col_nome(ramo: str, nato: float, cartella: Path, esegui) -> bool:
    """GitHub ha una richiesta unita da QUESTO ramo: con la sua stessa punta, o unita dopo la sua nascita.
    Una richiesta vecchia con lo stesso nome (i nomi tornano) non conta. Se gh non risponde: no, e il ramo resta."""
    punta = _git(["rev-parse", f"refs/heads/{ramo}"], cartella, esegui).stdout.strip()
    try:
        pr = esegui(["gh", "pr", "list", "--head", ramo, "--state", "merged", "--json", "headRefOid,mergedAt"],
                    cwd=str(cartella), capture_output=True, text=True, timeout=60)
        if pr.returncode != 0:
            return False
        return any((punta and x.get("headRefOid") == punta)
                   or datetime.fromisoformat(x.get("mergedAt") or "1970-01-01T00:00:00+00:00").timestamp() >= nato
                   for x in json.loads(pr.stdout or "[]"))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def _nato_alle(ramo: str, percorso: str | None, cartella: Path, esegui) -> float | None:
    """Quando è nato il ramo: prima riga del suo registro (reflog); se manca, data della cartella amministrativa
    del worktree (il file commondir, che git scrive solo alla nascita: la cartella stessa cambia data a ogni
    comando git). None se non si legge nessuna delle due."""
    registro = _git(["reflog", "show", "--date=unix", "--format=%gd", f"refs/heads/{ramo}", "--"], cartella, esegui)
    righe = (registro.stdout or "").split() if registro.returncode == 0 else []
    trovato = re.search(r"@\{(\d+)\}$", righe[-1]) if righe else None
    if trovato:
        return float(trovato.group(1))
    if not percorso:
        return None
    dati = _git(["rev-parse", "--absolute-git-dir"], Path(percorso), esegui)
    if dati.returncode != 0 or not dati.stdout.strip():
        return None
    try:
        return (Path(dati.stdout.strip()) / "commondir").stat().st_mtime
    except OSError:
        return None


def _nato_da_poco(ramo: str, percorso: str | None, cartella: Path, esegui) -> str | None:
    """Per un ramo a zero commit: la riga «Lascio …» se è nato da meno di ORE_GIOVANE ore o non si sa quando."""
    nato = _nato_alle(ramo, percorso, cartella, esegui)
    if nato is None:
        cosa = "nata la cartella" if percorso else "nato il ramo"
        return f"Lascio {ramo}: non riesco a sapere quando è {cosa}."
    minuti = max(0, int((time.time() - nato) // 60))
    if minuti >= ORE_GIOVANE * 60 or _pr_unita_col_nome(ramo, nato, cartella, esegui):
        return None
    chi = "cartella nata" if percorso else "ramo nato"
    return f"Lascio {ramo}: {chi} da poco ({minuti} minuti)."


def _cartella_pulita(percorso: str, cartella: Path, esegui) -> bool:
    """Pulita se non ci sono modifiche; il collegamento .venv non conta."""
    stato = _git(["status", "--porcelain"], Path(percorso), esegui)
    if stato.returncode != 0:
        return False
    return not [r for r in stato.stdout.splitlines() if r[3:].rstrip("/") != ".venv"]


def passo(cartella: Path, esegui=subprocess.run, applica: bool = True) -> list[str]:
    """Cancella i rami locali già nel ramo base (anche uniti con squash). Con applica=False dice solo cosa toglierebbe."""
    if _git(["rev-parse", "--verify", riferimento()], cartella, esegui).returncode != 0:
        return [f"{riferimento()} non trovato: non tolgo niente"]
    elenco = _git(["branch", "--format=%(refname:short)"], cartella, esegui)
    if elenco.returncode != 0:
        return ["non riesco a leggere i rami locali: non tolgo niente"]
    corrente = Path(_git(["rev-parse", "--show-toplevel"], cartella, esegui).stdout.strip()).resolve()
    worktree = _worktree_per_ramo(cartella, esegui)
    base = riferimento().removeprefix("origin/")
    righe: list[str] = []
    for ramo in (r.strip() for r in elenco.stdout.splitlines()):
        if not ramo.startswith(PREFISSI_PR):
            continue
        come = _in_main(ramo, cartella, esegui) if ramo.startswith(PREFISSI) else None
        if come is None and _pr_unita(ramo, cartella, esegui):
            come = "squash"
        if come is None:
            continue  # ha lavoro non in main
        if _sessione_viva(ramo, esegui):
            continue
        percorso = worktree.get(ramo)
        # «unito» = antenato del ramo base, cioè zero commit suoi: può essere un ramo appena nato (C93)
        giovane = _nato_da_poco(ramo, percorso, cartella, esegui) if come == "unito" else None
        if giovane:
            righe.append(giovane)
            continue
        if percorso:
            if Path(percorso).resolve() == corrente:
                continue
            if not _cartella_pulita(percorso, cartella, esegui):
                righe.append(f"Lascio {ramo}: la cartella {percorso} non è pulita.")
                continue
            if not applica:
                righe.append(f"Toglierei la cartella {percorso} e il ramo locale {ramo}: il lavoro è già in {base}.")
                continue
            if _git(["worktree", "remove", "--force", percorso], cartella, esegui).returncode != 0:
                righe.append(f"Lascio {ramo}: non riesco a togliere la cartella {percorso}.")
                continue
            righe.append(f"Tolta la cartella {percorso}.")
        if not applica:
            righe.append(f"Toglierei il ramo locale {ramo}: il lavoro è già in {base}.")
            continue
        # -D sempre: il ramo è già nel ramo base (controllato sopra). Con -d git controlla HEAD (main), che non ha
        # i commit di sviluppo (la promozione non unisce): rifiutava tutto («git non lo cancella»)
        if _git(["branch", "-D", ramo], cartella, esegui).returncode == 0:
            righe.append(f"Cancellato il ramo locale {ramo}: il lavoro è già in {base}.")
        else:
            righe.append(f"Lascio {ramo}: git non lo cancella.")
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
