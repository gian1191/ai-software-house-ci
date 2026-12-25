#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Agent): il codice lo scrive la casa, il foglio di esempio non si cambia; Agent chiede conferma."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

ESTENSIONI_CODICE = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".sh", ".bash", ".css",
                     ".html", ".htm")  # B57: confrontate in minuscolo
CARTELLE_ESCLUSE = ("tests", "tools/hooks", ".claude", "runs", "docs")
STRUMENTI_AGENTI = ("Agent", "Task")
# K95h: non è codice, ma da qui nasce il foglio dei progetti. Conta il nome, in ogni cartella e con ogni maiuscola.
FOGLIO_ESEMPIO = "house-config.example.json"
MOTIVO_ESEMPIO = ("Da house-config.example.json la casa copia il foglio dei progetti nuovi: una sessione non lo cambia da sola. "
                  "Leggerlo si può. Se serve cambiarlo, chiedi prima il sì a Titolare: poi il nome va dichiarato in "
                  ".claude/collegamento-minimo.txt, con la data del suo sì, e tolto a lavoro finito.")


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
    if nome.lower() == FOGLIO_ESEMPIO:
        return None if any(d and _dichiarato(percorso, d) for d in dichiarati) else ("blocca", MOTIVO_ESEMPIO)
    if not percorso.lower().endswith(ESTENSIONI_CODICE) or nome.startswith("test_"):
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


def _radice_del_file(percorso):
    """B57: la radice git del file (non quella della sessione); vuoto se il file non sta in un repository."""
    cartella = os.path.dirname(percorso)
    while cartella and not os.path.isdir(cartella) and os.path.dirname(cartella) != cartella:
        cartella = os.path.dirname(cartella)  # la cartella del file nuovo può non esserci ancora
    return comune.git(cartella, "rev-parse", "--show-toplevel") if os.path.isdir(cartella) else ""


def da_evento(evento):
    nome_strumento = evento.get("tool_name", "")
    percorso = comune.campo(evento, "file_path")
    cwd = evento.get("cwd") or "."
    radice = (percorso and os.path.isabs(percorso) and _radice_del_file(percorso)) \
        or comune.git(cwd, "rev-parse", "--show-toplevel") or cwd
    if percorso and os.path.isabs(percorso) and \
            os.path.commonpath([os.path.realpath(radice), os.path.realpath(percorso)]) != os.path.realpath(radice):
        return None
    dichiarati = _leggi_dichiarati(radice)
    return decidi(nome_strumento, percorso, dichiarati)


if __name__ == "__main__":
    comune.esegui(da_evento)
