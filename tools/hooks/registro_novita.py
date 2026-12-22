#!/usr/bin/env python3
"""Hook PreToolUse (Bash): blocca land se codice cambia senza riga nel registro novità."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
from documentazione import COMANDO, _e_codice

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import riferimento_git  # noqa: E402


def decidi(comando: str, file_cambiati: list[str], righe_aggiunte_registro: int):
    """
    Ritorna:
    - None se comando non è land/commit O nessun file_cambiati è codice
    - ('blocca', msg) se comando è land E righe_aggiunte_registro == 0
    - ('avvisa', msg) se comando è commit E righe_aggiunte_registro == 0
    - None altrimenti
    """
    trovato = COMANDO.search(comando or "")
    if not trovato:
        return None
    if not any(_e_codice(f) for f in file_cambiati):
        return None
    if righe_aggiunte_registro == 0:
        msg = "Manca una riga nel registro delle novità: scrivila in docs/architettura/07-novita-reverse-e-controlli.md."
        if trovato.group(1):  # land
            return ("blocca", msg)
        else:  # commit
            return ("avvisa", msg)
    return None


def da_evento(evento: dict):
    comando = comune.campo(evento, "command")
    if not COMANDO.search(comando):
        return None
    cwd = evento.get("cwd")
    file_cambiati = set()
    for argomenti in (("diff", "--name-only", "--cached"), ("diff", "--name-only"),
                      ("diff", "--name-only", f"{comune.riferimento()}...HEAD")):
        file_cambiati.update(comune.git(cwd, *argomenti).splitlines())
    # Calcola righe aggiunte nel registro delle novità
    # G15: sempre come testo, anche se il foglietto .gitattributes dice «binario».
    diff_registro = comune.git(cwd, *riferimento_git.diff_testo("--unified=0", f"{comune.riferimento()}...HEAD", "--",
                                                               "docs/architettura/07-novita-reverse-e-controlli.md"))
    righe_aggiunte = sum(1 for r in diff_registro.splitlines() if r.startswith("+") and not r.startswith("+++"))
    return decidi(comando, sorted(file_cambiati), righe_aggiunte)


if __name__ == "__main__":
    comune.esegui(da_evento)
