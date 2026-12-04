"""Pulizia dei rami locali ai/* e ai-house/* già nel ramo base (sviluppo o main) (senza ramo remoto).

La pulizia automatica guarda solo i rami origin/*: quando GitHub cancella il ramo
all'unione, il ramo locale (e la sua cartella di lavoro) restavano per sempre.
Qui si toglie solo ciò che è sicuro: ramo coperto da origin/main, nessuna sessione
viva, cartella pulita, mai la cartella in uso.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import sessione_attiva
from tools.ramo_base import riferimento

PREFISSI = ("ai/", "ai-house/")
# Rami dei thread: si toccano solo se GitHub conferma la PR unita con lo stesso ultimo commit.
PREFISSI_PR = PREFISSI + ("claude/",)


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
    """Ramo con remoto sparito e PR unita da GitHub con il suo stesso ultimo commit: il lavoro è già in main."""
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


def _cartella_pulita(percorso: str, cartella: Path, esegui) -> bool:
    """Pulita se non ci sono modifiche; il collegamento .venv non conta."""
    stato = _git(["status", "--porcelain"], Path(percorso), esegui)
    if stato.returncode != 0:
        return False
    return not [r for r in stato.stdout.splitlines() if r[3:].rstrip("/") != ".venv"]


def passo(cartella: Path, esegui=subprocess.run, applica: bool = True) -> list[str]:
    """Cancella i rami locali già in main (anche uniti con squash). Con applica=False dice solo cosa toglierebbe."""
    if _git(["rev-parse", "--verify", riferimento()], cartella, esegui).returncode != 0:
        return [f"{riferimento()} non trovato: non tolgo niente"]
    elenco = _git(["branch", "--format=%(refname:short)"], cartella, esegui)
    if elenco.returncode != 0:
        return ["non riesco a leggere i rami locali: non tolgo niente"]
    corrente = Path(_git(["rev-parse", "--show-toplevel"], cartella, esegui).stdout.strip()).resolve()
    worktree = _worktree_per_ramo(cartella, esegui)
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
        if percorso:
            if Path(percorso).resolve() == corrente:
                continue
            if not _cartella_pulita(percorso, cartella, esegui):
                righe.append(f"Lascio {ramo}: la cartella {percorso} non è pulita.")
                continue
            if not applica:
                righe.append(f"Toglierei la cartella {percorso} e il ramo locale {ramo}: il lavoro è già in main.")
                continue
            if _git(["worktree", "remove", "--force", percorso], cartella, esegui).returncode != 0:
                righe.append(f"Lascio {ramo}: non riesco a togliere la cartella {percorso}.")
                continue
            righe.append(f"Tolta la cartella {percorso}.")
        if not applica:
            righe.append(f"Toglierei il ramo locale {ramo}: il lavoro è già in main.")
            continue
        # -D sempre: il ramo è già nel ramo base (controllato sopra). Con -d git controlla HEAD (main), che non ha
        # i commit di sviluppo (la promozione non unisce): rifiutava tutto («git non lo cancella»)
        if _git(["branch", "-D", ramo], cartella, esegui).returncode == 0:
            righe.append(f"Cancellato il ramo locale {ramo}: il lavoro è già in main.")
        else:
            righe.append(f"Lascio {ramo}: git non lo cancella.")
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
