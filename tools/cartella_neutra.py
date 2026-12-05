"""La cartella condivisa non resta sul ramo main (con quel nome l'app attacca la PR 633 ai thread).

Due ripari: un gancio git «post-checkout» che la riporta subito sul ramo neutro e il giro di pulizia, che installa il
gancio se manca e rimette a posto la cartella.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

SEGNO = "# gancio-cartella-neutra"
# Sta tutto qui (non chiama file del progetto): deve funzionare anche dopo il checkout di un commit vecchio.
# Agisce solo nella cartella principale (non nei worktree) e solo in avanti: mai commit persi.
GANCIO = f"""#!/bin/sh
{SEGNO}: scritto da tools/cartella_neutra.py, non modificare a mano
[ "$3" = 1 ] || exit 0
[ "$(git rev-parse --absolute-git-dir)" = "$(cd "$(git rev-parse --git-common-dir)" && pwd -P)" ] || exit 0
[ "$(git symbolic-ref -q --short HEAD)" = main ] || exit 0
n=cartella-condivisa
if ! git rev-parse -q --verify "refs/heads/$n" >/dev/null; then
  git switch -q -c "$n"
elif git merge-base --is-ancestor "$n" main; then
  git branch -q -f "$n" main && git switch -q "$n"
elif git merge-base --is-ancestor main "$n"; then
  git switch -q "$n" && git branch -q -f main "$n"
fi
if [ "$(git symbolic-ref -q --short HEAD)" = "$n" ]; then
  git branch -q --set-upstream-to=origin/main "$n" 2>/dev/null
  echo "Cartella condivisa: resta sul ramo $n, che segue main (con il nome main l'app attacca la PR 633)." >&2
else
  echo "ATTENZIONE: la cartella condivisa resta su main: $n ha commit diversi." >&2
fi
exit 0
"""


def _git(cwd: Path, esegui, *argomenti: str) -> str:
    return esegui(["git", *argomenti], cwd=cwd, capture_output=True, text=True, timeout=60).stdout.strip()


def _ramo(cwd: Path, esegui) -> str:
    return _git(cwd, esegui, "rev-parse", "--abbrev-ref", "HEAD")


def installa(cwd: Path, applica: bool = True, esegui=subprocess.run) -> list[str]:
    """Scrive il gancio se manca o è vecchio; un gancio scritto da altri non si tocca."""
    percorso = _git(cwd, esegui, "rev-parse", "--git-path", "hooks/post-checkout")
    if not percorso:
        return []
    file = cwd / percorso
    attuale = file.read_text(encoding="utf-8") if file.exists() else ""
    if attuale == GANCIO and os.access(file, os.X_OK):
        return []
    if attuale and SEGNO not in attuale:
        return [f"Gancio della cartella condivisa NON installato: {file} esiste già ed è di altri."]
    if not applica:
        return ["Installerei il gancio che tiene la cartella condivisa fuori dal ramo main."]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(GANCIO, encoding="utf-8")
    file.chmod(0o755)
    return ["Installato il gancio che tiene la cartella condivisa fuori dal ramo main."]


def passo(cwd: Path, applica: bool = False, esegui=subprocess.run) -> list[str]:
    """Il riallineamento lo fa «session_sync.sh sync-main»: non tocca niente se la cartella ha modifiche non committate."""
    righe = installa(cwd, applica, esegui)
    if _ramo(cwd, esegui) != "main":
        return righe
    if not applica:
        return righe + ["Rimetterei la cartella condivisa sul ramo cartella-condivisa: ora è su main."]
    # RAMO_BASE=main: con l'interruttore su sviluppo «sync-main» da solo non farebbe niente
    esito = esegui(["bash", "tools/session_sync.sh", "sync-main"], cwd=cwd, capture_output=True, text=True,
                   env={**os.environ, "RAMO_BASE": "main"}, timeout=300)
    if _ramo(cwd, esegui) != "main":
        return righe + ["Cartella condivisa rimessa sul ramo cartella-condivisa: qualcuno l'aveva riportata su main."]
    motivo = (esito.stdout + esito.stderr).strip().splitlines()
    return righe + [f"Cartella condivisa ancora su main: {motivo[-1] if motivo else 'nessun messaggio'}"]
