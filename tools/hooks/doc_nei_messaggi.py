#!/usr/bin/env python3
"""Hook PreToolUse (messaggi all'utente): niente comando `land` da incollare se mancano i documenti.

I `land` che Claude lancia da sé passano da `documentazione.py`; quelli che scrive in un messaggio
perché l'utente li incolli nel Terminale no. Qui si legge il testo del messaggio: per ogni
`session_sync.sh land <tema>` si guardano i file già salvati in commit nel worktree `work/<tema>`
e, se c'è codice senza i due documenti, il messaggio è bloccato con l'elenco di cosa scrivere.
Le regole sono quelle di `tools/doc_obbligatoria.py` (le stesse del land). Nel dubbio: via libera."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
import documentazione

from tools import doc_obbligatoria, doc_prima_della_pr

LAND = re.compile(r"session_sync\.sh\s+land\s+([A-Za-z0-9][A-Za-z0-9._-]{0,60})")


def temi_in(testo):
    """I temi dei `land` scritti nel testo, senza doppioni e in ordine."""
    return list(dict.fromkeys(LAND.findall(testo or "")))


def cosa_scrivere(tema, mancano):
    """Righe con i file da creare, uno per ogni documento che manca."""
    righe = []
    for cartella, contenuto in doc_prima_della_pr.CONTENUTI.items():
        if any(cartella + "/" in frase for frase in mancano):
            righe.append(f"- {cartella}/{tema}-novita.md: {contenuto}")
    return righe


def decidi(testo, file_del_tema):
    """`file_del_tema(tema)` -> file cambiati in commit, oppure None se il worktree non c'è."""
    problemi = []
    for tema in temi_in(testo):
        cambiati = file_del_tema(tema)
        if cambiati is None:
            continue
        mancano = doc_obbligatoria.manca_documentazione(cambiati)
        if mancano:
            problemi.append(f"«{tema}»: {mancano[0]}\n" + "\n".join(cosa_scrivere(tema, mancano)))
    if not problemi:
        return None
    return ("blocca", "Non dare da incollare un `land` se la documentazione non è nel commit: il land si fermerebbe.\n"
            + "\n".join(problemi)
            + "\nScrivi i documenti, fai commit e poi rimanda il messaggio.")


def _radice(cwd):
    comune_git = comune.git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.dirname(comune_git) if comune_git else None


def cambiati_nel_worktree(cwd, tema):
    """File cambiati in commit rispetto al ramo base nel worktree work/<tema>; None se non esiste."""
    radice = _radice(cwd)
    cartella = os.path.join(radice, "work", tema) if radice else ""
    if not cartella or not os.path.isdir(cartella):
        return None
    uscita = comune.git(cartella, "diff", "--name-only", f"{comune.riferimento()}...HEAD", timeout=20)
    return uscita.splitlines()


def da_evento(evento):
    testo = comune.campo(evento, "text") or comune.campo(evento, "message")
    if "session_sync.sh" not in testo:
        return None
    return decidi(testo, lambda tema: cambiati_nel_worktree(evento.get("cwd"), tema))


if __name__ == "__main__":
    comune.esegui(da_evento)
