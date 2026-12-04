#!/usr/bin/env python3
"""Hook PreToolUse (Bash, creazione PR di GitHub): con il tetto raggiunto Claude non apre un'altra PR.

Stesse regole della casa (`tools/tetto_pr.py`): contano tutte le PR aperte, tranne la promozione
sviluppo → main, che è anche l'unica che si può aprire a tetto pieno. Se GitHub non risponde, via libera.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import comune

INIZIO = r"(?:^|&&|\|\||;|\n)\s*(?:\S*/)?gh\s+"
CREA = re.compile(INIZIO + r"pr\s+(?:create|reopen)\b[^;&|\n]*")
API = re.compile(INIZIO + r"api\s+(?=[^;&|\n]*repos/[^/\s]+/[^/\s]+/pulls(?:\s|$|['\"]))"
                 r"(?=[^;&|\n]*\s(?:-f|-F|--field|--raw-field|--input|-X\s*POST|--method[\s=]POST)\b)")
PROMOZIONE = (re.compile(r"(?:--base|-B)[\s=]+['\"]?main\b"), re.compile(r"(?:--head|-H)[\s=]+['\"]?sviluppo\b"))
STRUMENTO = re.compile(r"mcp__.*create_pull_request$")


def apre_una_pr(evento):
    """Vero se l'evento sta per aprire una PR che occupa un posto."""
    if STRUMENTO.search(str(evento.get("tool_name", ""))):
        dati = evento.get("tool_input") or {}
        return not (dati.get("base") == "main" and dati.get("head") == "sviluppo")
    comando = comune.campo(evento, "command")
    trovato = CREA.search(comando)
    if trovato:
        return not all(p.search(trovato.group(0)) for p in PROMOZIONE)
    return bool(API.search(comando))


def decidi(aperte, tetto):
    from tools import tetto_pr
    if aperte is None or not tetto_pr.pieno(aperte, tetto):
        return None
    return ("blocca", f"Ci sono già {aperte} PR aperte (tetto {tetto}): non aprirne un'altra. "
            "Chiudi quelle che non servono più e cancella il loro ramo (mai sviluppo o main).")


def da_evento(evento):
    if not apre_una_pr(evento):
        return None
    from tools import pr_aperte, tetto_pr
    from tools.percorsi_ordini import cartella_ordini
    from pathlib import Path
    comune_git = comune.git(evento.get("cwd"), "rev-parse", "--path-format=absolute", "--git-common-dir")
    radice = Path(os.path.dirname(comune_git)) if comune_git else Path(".")
    return decidi(pr_aperte.conta_ai_house(), tetto_pr.leggi_tetto(cartella_ordini(radice / "runs")))


if __name__ == "__main__":
    comune.esegui(da_evento)
