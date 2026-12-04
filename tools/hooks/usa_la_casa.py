#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Agent): il codice lo scrive la casa; Agent chiede conferma."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

ESTENSIONI_CODICE = (".py", ".js", ".ts", ".sh", ".css", ".html")
CARTELLE_ESCLUSE = ("tests", "tools/hooks", ".claude", "runs", "docs")
STRUMENTI_AGENTI = ("Agent", "Task")


def _in_cartella(percorso, cartella):
    """Vero se `cartella` è una cartella intera del percorso (non un pezzo di nome)."""
    return f"/{cartella}/" in "/" + percorso.replace("\\", "/").lstrip("/")


def _dichiarato(percorso, dichiarato):
    normale = "/" + percorso.lstrip("/")
    voce = "/" + dichiarato.strip("/")
    return normale.endswith(voce) or (voce + "/") in normale


def decidi(nome_strumento, percorso, dichiarati):
    if nome_strumento in STRUMENTI_AGENTI:
        return ("chiedi", "Stai per far lavorare altri agenti Claude: serve davvero? Il lavoro va dato alla software house, Claude solo per coordinare.")

    nome = os.path.basename(percorso)
    if not percorso.endswith(ESTENSIONI_CODICE) or nome.startswith("test_"):
        return None
    if any(_in_cartella(percorso, cartella) for cartella in CARTELLE_ESCLUSE):
        return None
    if any(d and _dichiarato(percorso, d) for d in dichiarati):
        return None
    return ("blocca", "Il codice lo scrive la software house: dai un ordine piccolo (start_house.py --sviluppo). A mano solo il collegamento minimo, e va dichiarato in .claude/collegamento-minimo.txt (un pezzo di percorso per riga).")


def _leggi_dichiarati(cwd):
    percorso = os.path.join(cwd, ".claude", "collegamento-minimo.txt")
    if not os.path.isfile(percorso):
        return []
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return [riga.strip() for riga in f if riga.strip() and not riga.strip().startswith("#")]
    except Exception:
        return []


def da_evento(evento):
    nome_strumento = evento.get("tool_name", "")
    percorso = comune.campo(evento, "file_path")
    cwd = evento.get("cwd") or "."
    radice = comune.git(cwd, "rev-parse", "--show-toplevel") or cwd
    if percorso and os.path.isabs(percorso) and \
            os.path.commonpath([os.path.realpath(radice), os.path.realpath(percorso)]) != os.path.realpath(radice):
        return None
    dichiarati = _leggi_dichiarati(radice)
    return decidi(nome_strumento, percorso, dichiarati)


if __name__ == "__main__":
    comune.esegui(da_evento)
