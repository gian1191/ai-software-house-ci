#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Edit, Write): niente modelli o chiavi a pagamento senza richiesta."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


def decidi(nome_strumento, percorso, testo):
    if nome_strumento == "Bash":
        if re.search(r"--claude(\s|=)", testo):
            return ("chiedi", "Questo lancio usa Claude a pagamento: lo ha chiesto Titolare?")
        return None
    if percorso.endswith("house-config.json") and "anthropic" in testo.lower() \
            and re.search(r'"enabled"\s*:\s*true', testo):
        return ("blocca", "Non si accende Claude a pagamento da soli: serve la richiesta di Titolare.")
    if re.search(r"ANTHROPIC_API_KEY\s*=\s*\S{8,}", testo):
        return ("blocca", "Non si scrivono chiavi a pagamento nei file.")
    return None


def da_evento(evento):
    nome = evento.get("tool_name") or ""
    percorso = comune.campo(evento, "file_path")
    testo = comune.campo(evento, "command") or comune.campo(evento, "new_string") \
        or comune.campo(evento, "content")
    return decidi(nome, percorso, testo)


if __name__ == "__main__":
    comune.esegui(da_evento)
