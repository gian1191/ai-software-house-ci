"""Un ramo senza PR è «superato» se main ha già riscritto tutti i suoi file (sola lettura).

Le funzioni che main non ha più con lo stesso nome non bloccano: main le ha riscritte con altri nomi.
Il motivo le elenca, e prima di togliere il ramo la pulizia ne salva una copia in un tag archivio/."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from tools.ramo_base import riferimento

ORE_MINIME_SUPERATO = 72.0  # più prudente delle 24 ore degli altri casi
_DEF = re.compile(r"^(?:def|class)\s+([A-Za-z_0-9]+)", re.MULTILINE)


def _git(args, cartella: Path, esegui=subprocess.run):
    return esegui(["git", *args], cwd=str(cartella), capture_output=True, text=True, timeout=120)


def _funzioni(testo: str) -> set[str]:
    return set(_DEF.findall(testo or ""))


def ramo_superato(ramo: str, cartella: Path, esegui=subprocess.run) -> str | None:
    """Il motivo per cui il ramo è superato da main, oppure None (nel dubbio None: il ramo resta).

    Vale solo se, per ogni file toccato dal ramo: (1) esiste ancora in origin/main, (2) main l'ha modificato
    dopo la base del ramo, (3) le def/class del ramo che in main non ci sono più vengono solo elencate nel motivo.
    """
    base = _git(["merge-base", riferimento(), ramo], cartella, esegui)
    if base.returncode != 0 or not base.stdout.strip():
        return None
    base_sha = base.stdout.strip()
    file_ramo = _git(["diff", "--name-only", base_sha, ramo], cartella, esegui)
    nomi = [f for f in (file_ramo.stdout or "").splitlines() if f.strip()]
    if file_ramo.returncode != 0 or not nomi:
        return None
    mancanti: list[str] = []
    for nome in nomi:
        in_main = _git(["show", f"{riferimento()}:{nome}"], cartella, esegui)
        if in_main.returncode != 0:
            return None  # il file in main non c'è: lavoro che main non ha
        dopo = _git(["log", "--format=%h", f"{base_sha}..{riferimento()}", "--", nome], cartella, esegui)
        if not (dopo.stdout or "").strip():
            return None  # main non l'ha toccato: il ramo non è stato rifatto, è lavoro non unito
        if nome.endswith(".py") and not nome.startswith("tests/"):
            nel_ramo = _git(["show", f"{ramo}:{nome}"], cartella, esegui)
            if nel_ramo.returncode != 0:
                return None
            mancanti += sorted(_funzioni(nel_ramo.stdout) - _funzioni(in_main.stdout))
    if mancanti:
        return ("main ha già riscritto tutti i suoi file; funzioni del ramo con altro nome in main: "
                + ", ".join(mancanti[:6]) + (" …" if len(mancanti) > 6 else "") + " (superato)")
    return "main ha già riscritto tutti i suoi file e al ramo non manca nessuna funzione (superato)"
