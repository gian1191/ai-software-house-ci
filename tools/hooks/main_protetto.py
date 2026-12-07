#!/usr/bin/env python3
"""Hook PreToolUse (Bash): niente push forzati, niente scritture dirette su main, niente PR che partono da main."""
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

PROTETTI = ("main", "master", "cartella-condivisa")  # l'ultimo è il ramo della cartella condivisa
NON_CANCELLABILI = ("main", "master", "sviluppo", "cartella-condivisa")
MOTIVO_CANCELLA = "Mai cancellare main o sviluppo, per nessun motivo."
MOTIVO_FORZA = "Mai forzare un push."
MOTIVO_MAIN = "Mai scrivere direttamente su main: usa il tuo ramo e tools/session_sync.sh land."
MOTIVO_PR = ("Mai aprire una PR che parte da main: resta poi attaccata a ogni thread, anche dopo l'unione. "
             "Per portare main in sviluppo c'è tools/promozione_allinea.py; altrimenti parti da un ramo tuo.")


def _pr_da_protetto(parole, ramo):
    """`gh pr create` con testa main (scritta, o sottintesa perché si è su main) e la stessa cosa via `gh api`."""
    if len(parole) < 3 or os.path.basename(parole[0]) != "gh":
        return False
    crea = parole[1:3] == ["pr", "create"]
    api = parole[1] == "api" and any(re.search(r"repos/[^/]+/[^/]+/pulls$", p) for p in parole)
    if not (crea or api):
        return False
    testa = None
    for i, parola in enumerate(parole):
        if crea and parola in ("--head", "-H") and i + 1 < len(parole):
            testa = parole[i + 1]
        elif crea and parola.startswith(("--head=", "-H")) and len(parola) > 2:
            testa = parola.removeprefix("--head=").removeprefix("-H").removeprefix("=")
        elif api and "head=" in parola:
            testa = parola.split("head=", 1)[1]
    if testa is None:
        return crea and ramo in PROTETTI
    return testa.split(":")[-1] in PROTETTI


def _punta_a_protetto(argomento):
    destinazione = argomento.split(":")[-1].removeprefix("refs/heads/")
    return destinazione in PROTETTI


_PREFISSI_RAMO = ("refs/heads/", "refs/remotes/", "remotes/", "origin/", "heads/", "/")


def _nome_ramo(argomento):
    """Il nome semplice, minuscolo: «heads/main», «/main», «HEADS/Main» diventano «main» (K57: git completa da solo)."""
    nome = argomento.split(":")[-1].strip().lower()
    cambiato = True
    while cambiato:
        cambiato = False
        for prefisso in _PREFISSI_RAMO:
            if nome.startswith(prefisso):
                nome, cambiato = nome[len(prefisso):].strip(), True
    return nome


def _cancella_protetto(resto):
    """`git push origin --delete sviluppo`, `git push origin :sviluppo`, `git branch -D sviluppo`."""
    if resto[0] == "push":
        parole = [p for p in resto[1:] if not p.startswith("-")][1:]
        con_delete = any(p in ("--delete", "-d") for p in resto[1:])
        return any(_nome_ramo(p) in NON_CANCELLABILI and (con_delete or p.startswith(":")) for p in parole)
    if resto[0] == "branch" and any(p in ("-d", "-D", "--delete") for p in resto[1:]):
        return any(_nome_ramo(p) in NON_CANCELLABILI for p in resto[1:] if not p.startswith("-"))
    return False


def _segmento(parole, ramo, ramo_di):
    if "session_sync.sh" in " ".join(parole[:2]):
        return None
    if _pr_da_protetto(parole, ramo):
        return ("blocca", MOTIVO_PR)
    if not parole or parole[0] != "git":
        return None
    resto = parole[1:]
    while resto and resto[0].startswith("-"):  # git -C cartella ...
        if resto[0] == "-C" and len(resto) > 1 and ramo_di:
            ramo = ramo_di(resto[1])
        resto = resto[2:] if resto[0] in ("-C", "-c") else resto[1:]
    if not resto:
        return None
    if _cancella_protetto(resto):
        return ("blocca", MOTIVO_CANCELLA)
    if resto[0] == "commit":
        return ("blocca", MOTIVO_MAIN) if ramo in PROTETTI else None
    if resto[0] != "push":
        return None
    opzioni = [p for p in resto[1:] if p.startswith("-")]
    altri = [p for p in resto[1:] if not p.startswith("-")]
    if any(o in ("--force", "-f", "--force-with-lease") or o.startswith("--force-with-lease=")
           for o in opzioni) or any(p.startswith("+") for p in altri):
        return ("blocca", MOTIVO_FORZA)
    if "--delete" in opzioni or "-d" in opzioni:
        return None
    refspec = altri[1:]
    if any(_punta_a_protetto(p) for p in refspec) or (not refspec and ramo in PROTETTI):
        return ("blocca", MOTIVO_MAIN)
    return None


def _senza_testi_incorporati(comando):
    """Toglie i blocchi `<<EOF ... EOF`: sono testo, non comandi."""
    righe, fine = [], None
    for riga in (comando or "").split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = re.search(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?", riga)
            fine = trovato.group(1) if trovato else None
        elif riga.strip() == fine:
            fine = None
    return "\n".join(righe)


def decidi(comando, ramo_corrente, ramo_di=None):
    """`ramo_di(cartella)` dà il ramo di una cartella: serve per `cd x && git commit` e `git -C x`."""
    ramo = ramo_corrente
    for pezzo in re.split(r"&&|\|\||;|\||\n", _senza_testi_incorporati(comando)):
        try:
            parole = shlex.split(pezzo)
        except ValueError:
            parole = pezzo.split()
        if len(parole) == 2 and parole[0] == "cd" and ramo_di:
            ramo = ramo_di(parole[1])
        risultato = _segmento(parole, ramo, ramo_di)
        if risultato:
            return risultato
    return None


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if "git" not in comando and "gh " not in comando:
        return None
    cwd = evento.get("cwd") or "."

    def ramo_di(cartella):
        return comune.git(os.path.join(cwd, os.path.expanduser(cartella)), "rev-parse", "--abbrev-ref", "HEAD")

    return decidi(comando, ramo_di("."), ramo_di)


if __name__ == "__main__":
    comune.esegui(da_evento)
