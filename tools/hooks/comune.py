"""Parti in comune degli hook di Claude Code: lettura dell'evento, risposta, comandi git.

Ogni hook ha una funzione `da_evento(evento)` che ritorna None (via libera) oppure
(azione, motivo) con azione 'blocca', 'chiedi' o 'avvisa'. Qui si trasforma in risposta.
"""
import json
import os
import re
import subprocess
import sys


def rispondi(evento, risultato):
    """Ritorna (codice_uscita, testo_stdout, testo_stderr) per l'evento e il risultato dell'hook."""
    if not risultato:
        return 0, "", ""
    azione, motivo = risultato
    if azione == "avvisa":
        return 0, json.dumps({"systemMessage": motivo}, ensure_ascii=False), ""
    if evento == "Stop":
        if azione == "blocca":
            return 0, json.dumps({"decision": "block", "reason": motivo}, ensure_ascii=False), ""
        return 0, "", ""
    if azione == "blocca":
        return 2, "", motivo
    if azione == "chiedi":
        risposta = {"hookSpecificOutput": {
            "hookEventName": evento or "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": motivo,
        }}
        return 0, json.dumps(risposta, ensure_ascii=False), ""
    return 0, "", ""


def riferimento():
    """Ramo remoto dove la casa pubblica (origin/main oppure origin/sviluppo): stessa regola di tools/ramo_base.py."""
    nome = os.environ.get("RAMO_BASE", "").strip()
    if not nome and "unittest" not in sys.modules:  # le prove non leggono l'interruttore reale
        try:
            radice = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                    capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            radice = ""
        try:
            nome = open(os.path.join(os.path.dirname(radice), "runs", "ramo-base.txt"), encoding="utf-8").read().strip() if radice else ""
        except OSError:
            nome = ""
    return "origin/" + (nome if re.match(r"^[A-Za-z0-9][A-Za-z0-9/_-]*$", nome) else "main")


def git(cwd, *argomenti, timeout=10):
    """Uscita di git come testo, vuota in caso di errore."""
    try:
        r = subprocess.run(["git", "-C", cwd or ".", *argomenti], capture_output=True,
                           text=True, timeout=timeout)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def esegui(da_evento):
    """Legge l'evento da stdin, chiama `da_evento` e risponde. Mai un errore: nel dubbio via libera."""
    try:
        evento = json.load(sys.stdin)
        if not isinstance(evento, dict):
            raise ValueError
        codice, out, err = rispondi(evento.get("hook_event_name"), da_evento(evento))
    except Exception:
        sys.exit(0)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(codice)


def campo(evento, nome):
    """Valore di un campo di tool_input, testo vuoto se manca."""
    dati = evento.get("tool_input")
    valore = dati.get(nome) if isinstance(dati, dict) else None
    return valore if isinstance(valore, str) else ""


def stato_dir():
    """Cartella dove gli hook ricordano cose fra un evento e l'altro."""
    cartella = os.environ.get("HOOK_STATO") or os.path.expanduser("~/.claude/hook-stato")
    os.makedirs(cartella, exist_ok=True)
    return cartella
