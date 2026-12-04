#!/usr/bin/env python3
"""Hook PreToolUse (Bash): niente suite completa a mano, solo test mirati ai moduli toccati."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = ("Suite completa vietata nei thread: lancia solo i test dei moduli toccati, "
          "es. .venv/bin/python -m unittest tests.test_xxx (python del worktree). "
          "Il land è già mirato da solo (tools/test_mirati_land.py). "
          "Se Titolare la vuole davvero, premetti SUITE_COMPLETA=1 al comando.")
SUITE = re.compile(r"unittest\s+discover\b|(?:^|[;&|(]\s*|\s-m\s+)(?:\S*/)?(?:pytest|py\.test)\b")
MIRATO = re.compile(r"\btests?[./]\S*test_\w+|\btest_\w+(?:\.py)?\b|\s-k\s|\s-p\s|\s--pattern\b")
ECCEZIONI = ("SUITE_COMPLETA=1", "session_sync.sh", "test_mirati")


def decidi(comando):
    comando = comando or ""
    if not SUITE.search(comando) or any(e in comando for e in ECCEZIONI):
        return None
    if MIRATO.search(comando):
        return None
    return ("blocca", MOTIVO)


def da_evento(evento):
    return decidi(comune.campo(evento, "command"))


if __name__ == "__main__":
    comune.esegui(da_evento)
