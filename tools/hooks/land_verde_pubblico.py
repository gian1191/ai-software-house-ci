#!/usr/bin/env python3
"""Hook PreToolUse (Bash): `session_sync.sh land <tema>` da Claude solo con il verde letto sul repo pubblico e test mirati.

Per le sessioni Claude (la casa ha il suo flusso e non passa da qui). Richiede:
1. la prova runs/verde-pubblico/<tema>.ok dello stesso commit (la scrive `tools.controlli_pubblici pr`), se
   l'interruttore runs/controlli-pubblici.txt vale 1;
2. TEST_CMD impostato con i soli moduli toccati: il land predefinito lancia la suite intera e fallisce per interferenze.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import comune

LAND = re.compile(r"session_sync\.sh\s+land\s+([A-Za-z0-9][A-Za-z0-9._-]*)")
TEST_CMD = re.compile(r"\bTEST_CMD=")


def decidi(comando, radice, sha):
    trovato = LAND.search(comando or "")
    if not trovato:
        return None
    from tools import verde_pubblico_prova
    if not TEST_CMD.search(comando):
        return ("blocca", "Land senza TEST_CMD: lancerebbe la suite intera (20 min, fallisce per interferenze). "
                "Imposta TEST_CMD con il python a percorso completo e solo i moduli toccati.")
    motivo = verde_pubblico_prova.motivo_blocco(radice, trovato.group(1), sha)
    return ("blocca", "Land bloccato: " + motivo) if motivo else None


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if "session_sync.sh" not in comando:
        return None
    git_dir = comune.git(evento.get("cwd"), "rev-parse", "--path-format=absolute", "--git-common-dir")
    radice = os.path.dirname(git_dir) if git_dir else "."
    tema = LAND.search(comando)
    sha = comune.git(os.path.join(radice, "work", tema.group(1)), "rev-parse", "HEAD") if tema else ""
    return decidi(comando, radice, sha)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")  # K05: nel dubbio ferma
