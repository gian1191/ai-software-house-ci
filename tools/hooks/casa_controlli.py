#!/usr/bin/env python3
"""Modulo per eseguire i controlli hook della casa a fine sessione."""
import json
import os
import subprocess
import sys


def esegui_hook(script, evento, cwd, timeout=20):
    """
    Lancia uno script hook passando l'evento su stdin come JSON.
    
    Ritorna:
    - None se nessun output rilevante
    - ('blocca', motivo) per exit code 2 o decision block
    - ('chiedi', motivo) per permissionDecision ask
    - ('avvisa', testo) per systemMessage
    """
    try:
        risultato = subprocess.run(
            [sys.executable, script],
            input=json.dumps(evento, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            timeout=timeout,
            cwd=cwd,
        )
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None

    # Exit code 2 -> blocca con stderr
    if risultato.returncode == 2:
        errore = risultato.stderr.decode("utf-8", errors="replace").strip()
        return ("blocca", errore) if errore else ("blocca", "Hook terminato con codice 2")

    # Prova a parsare stdout come JSON
    stdout = risultato.stdout.decode("utf-8", errors="replace").strip()
    if not stdout:
        return None

    try:
        dati = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(dati, dict):
        return None

    # permissionDecision == 'ask' (Claude Code lo mette dentro hookSpecificOutput)
    specifico = dati.get("hookSpecificOutput")
    if not isinstance(specifico, dict):
        specifico = dati
    if specifico.get("permissionDecision") == "ask":
        motivo = (specifico.get("permissionDecisionReason") or specifico.get("motivo")
                  or specifico.get("reason") or "Conferma richiesta")
        return ("chiedi", motivo)

    # decision == 'block'
    if dati.get("decision") == "block":
        reason = dati.get("reason") or dati.get("motivo") or "Bloccato dall'hook"
        return ("blocca", reason)

    # systemMessage
    if "systemMessage" in dati:
        testo = dati["systemMessage"]
        if isinstance(testo, str) and testo.strip():
            return ("avvisa", testo.strip())

    return None


def controlla_sessione(cwd, cartella_hook, file_cambiati):
    """
    Esegue gli script hook standard presenti in cartella_hook.
    
    Ritorna lista di tuple (nome_script, azione, motivo) per messaggi non vuoti.
    """
    messaggi = []
    
    # Evento Stop base
    evento_stop = {"hook_event_name": "Stop", "cwd": cwd, "stop_hook_active": False}
    
    # 1. lavoro_non_salvato.py -> Stop
    script = os.path.join(cartella_hook, "lavoro_non_salvato.py")
    if os.path.isfile(script):
        res = esegui_hook(script, evento_stop, cwd)
        if res:
            messaggi.append(("lavoro_non_salvato", res[0], res[1]))
    
    # 2. pulizia_rami.py -> Stop
    script = os.path.join(cartella_hook, "pulizia_rami.py")
    if os.path.isfile(script):
        res = esegui_hook(script, evento_stop, cwd)
        if res:
            messaggi.append(("pulizia_rami", res[0], res[1]))
    
    # 3. documentazione.py -> PreToolUse Bash con comando git commit
    script = os.path.join(cartella_hook, "documentazione.py")
    if os.path.isfile(script):
        evento_doc = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m 'messaggio'"},
            "cwd": cwd,
        }
        res = esegui_hook(script, evento_doc, cwd)
        if res:
            messaggi.append(("documentazione", res[0], res[1]))
    
    # 4. rete_regressioni.py -> PreToolUse Bash con il land: a fine sessione la casa passa dalla stessa rete di Claude
    script = os.path.join(cartella_hook, "rete_regressioni.py")
    if os.path.isfile(script):
        evento_rete = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "tools/session_sync.sh land sessione"},
            "cwd": cwd,
        }
        res = esegui_hook(script, evento_rete, cwd)
        if res:
            messaggi.append(("rete_regressioni", res[0], res[1]))

    # 5. testi_italiano.py -> PostToolUse Write per ogni .txt in file_cambiati
    script = os.path.join(cartella_hook, "testi_italiano.py")
    if os.path.isfile(script):
        for percorso in file_cambiati:
            if percorso.endswith(".txt"):
                try:
                    with open(os.path.join(cwd, percorso), "r", encoding="utf-8") as f:
                        contenuto = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                evento_txt = {
                    "hook_event_name": "PostToolUse",
                    "tool_name": "Write",
                    "tool_input": {"file_path": percorso, "content": contenuto},
                    "cwd": cwd,
                }
                res = esegui_hook(script, evento_txt, cwd)
                if res:
                    messaggi.append(("testi_italiano", res[0], res[1]))
    
    return messaggi


def riassunto(messaggi):
    """
    Formatta i messaggi in italiano, una riga per messaggio.
    
    Formato: "Attenzione (nome_script): motivo"
    Lista vuota -> stringa vuota.
    """
    if not messaggi:
        return ""
    righe = []
    for nome, azione, motivo in messaggi:
        righe.append(f"Attenzione ({nome}): {motivo}")
    return "\n".join(righe)

