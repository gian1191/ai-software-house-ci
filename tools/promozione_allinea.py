"""Dopo una promozione porta main dentro sviluppo, così la PR sviluppo→main non risulta mai «in conflitto».

La promozione mette in main un albero nuovo (solo i file di produzione di sviluppo) senza unire i rami: sviluppo non
conosce i commit di promozione di main e GitHub vede un conflitto. Qui si crea in sviluppo un commit di unione che
ha come genitori sviluppo e main ma TENE L'ALBERO DI SVILUPPO: nessun file cambia, nessuna riga si perde.
Niente checkout, niente force: si spinge solo in avanti; se sviluppo si è mosso nel frattempo si riprova.
Se main ha commit che non sono promozioni non si tocca niente (lo dice la riga restituita).
L'identità dell'autore (GIT_AUTHOR_NAME / GIT_COMMITTER_NAME) viene fornita dal chiamante via env per
far funzionare commit-tree anche su runner senza configurazione git globale.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

PROMOZIONI = ("Promozione da sviluppo", "Promozione sviluppo")  # i commit che la promozione stessa lascia in main
MESSAGGIO = "Unisce main in sviluppo (promozioni): tenuta la versione di sviluppo, nessun file cambia"
TENTATIVI = 3

# Variabili d'ambiente per l'identità Git usate da commit-tree quando manca la configurazione locale
GIT_AUTHOR_NAME = "GIT_AUTHOR_NAME"
GIT_AUTHOR_EMAIL = "GIT_AUTHOR_EMAIL"
GIT_COMMITTER_NAME = "GIT_COMMITTER_NAME"
GIT_COMMITTER_EMAIL = "GIT_COMMITTER_EMAIL"
IDENTITA_GIT = (GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL)


def _git(cartella: Path, args: list[str], esegui=subprocess.run):
    """Esegue un comando git nella cartella data, iniettando l'identità per commit-tree se presente nell'env."""
    ambiente = {**os.environ}
    if args and args[0] == "commit-tree":
        for chiave in IDENTITA_GIT:
            valore = os.environ.get(chiave)
            if valore:
                ambiente[chiave] = valore
    return esegui(["git", *args], cwd=str(cartella), capture_output=True, text=True, env=ambiente)


def _solo_promozioni(cartella: Path, esegui) -> bool:
    r = _git(cartella, ["log", "origin/main", "--not", "origin/sviluppo", "--format=%s"], esegui)
    return r.returncode == 0 and all(not riga or riga.startswith(PROMOZIONI) for riga in r.stdout.splitlines())


def porta_main_in_sviluppo(cartella: Path, esegui=subprocess.run) -> str:
    """Una riga di esito. Non solleva mai: un problema qui non deve fermare la promozione."""
    try:
        for _ in range(TENTATIVI):
            if _git(cartella, ["fetch", "-q", "origin", "main", "sviluppo"], esegui).returncode != 0:
                return "allineamento di sviluppo a main non fatto: fetch non riuscito"
            if _git(cartella, ["merge-base", "--is-ancestor", "origin/main", "origin/sviluppo"], esegui).returncode == 0:
                return "sviluppo contiene già main: la PR di controllo non è in conflitto"
            if not _solo_promozioni(cartella, esegui):
                return "allineamento non fatto: main ha commit che non sono promozioni"
            r_sviluppo = _git(cartella, ["rev-parse", "origin/sviluppo"], esegui)
            if r_sviluppo.returncode != 0:
                return "allineamento non fatto: impossibile leggere origin/sviluppo"
            sviluppo = r_sviluppo.stdout.strip()
            r_albero = _git(cartella, ["rev-parse", "origin/sviluppo^{tree}"], esegui)
            if r_albero.returncode != 0:
                return "allineamento non fatto: impossibile leggere l'albero di sviluppo"
            albero = r_albero.stdout.strip()
            r_main = _git(cartella, ["rev-parse", "origin/main"], esegui)
            if r_main.returncode != 0:
                return "allineamento non fatto: impossibile leggere origin/main"
            main = r_main.stdout.strip()
            nuovo = _git(cartella, ["commit-tree", albero, "-p", sviluppo, "-p", main, "-m", MESSAGGIO], esegui)
            if nuovo.returncode != 0:
                return "allineamento non fatto: commit di unione non creato"
            commit = nuovo.stdout.strip()
            if _git(cartella, ["push", "-q", "origin", f"{commit}:refs/heads/sviluppo"], esegui).returncode == 0:
                return f"main portato in sviluppo ({commit[:8]}): la PR di controllo non va più in conflitto"
        return "allineamento non fatto: sviluppo si muove di continuo, riprovo al prossimo giro"
    except Exception as errore:
        return f"allineamento non fatto: {errore}"
