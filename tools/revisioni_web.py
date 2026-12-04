#!/usr/bin/env python3
"""Funzioni per gestire le revisioni web: elenco lavori in attesa e conferma via libera."""
import re
import subprocess
from pathlib import Path

TEMA_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _git(root, *args) -> str:
    """Esegue un comando git nella root specificata e restituisce stdout o stringa vuota."""
    try:
        risultato = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return risultato.stdout.strip() if risultato.returncode == 0 else ""


def _file_ok(root, tema) -> Path:
    """Restituisce il percorso del file .ok per il tema dato."""
    return Path(root) / "runs" / "revisioni" / f"{tema}.ok"


def _riga(root, ramo) -> str:
    """Genera la riga descrittiva per un ramo: 'Cambia N file: oggetto'."""
    oggetto = _git(root, "log", "-1", "--format=%s", ramo)
    diff_output = _git(root, "diff", "--name-only", f"origin/main...{ramo}")
    file_toccati = [f for f in diff_output.splitlines() if f]
    n = len(file_toccati)
    if n != 1:
        return f"Cambia {n} file: {oggetto}"
    else:
        return f"Cambia 1 file: {oggetto}"


def lavori_in_attesa(root) -> list[dict]:
    """Restituisce la lista dei lavori in attesa di revisione."""
    refs_output = _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/ai/")
    risultato = []
    for nome in refs_output.splitlines():
        if not nome.startswith("ai/"):
            continue
        tema = nome[len("ai/"):]
        if not TEMA_VALIDO.fullmatch(tema):
            continue
        count_output = _git(root, "rev-list", "--count", f"origin/main..{nome}")
        if count_output == "0" or count_output == "":
            continue
        if _file_ok(root, tema).exists():
            continue
        risultato.append({"tema": tema, "riga": _riga(root, nome)})
    risultato.sort(key=lambda x: x["tema"])
    return risultato


def conferma(root, tema) -> bool:
    """Registra il via libera creando il file .ok. Restituisce True se riesce."""
    if not isinstance(tema, str) or TEMA_VALIDO.fullmatch(tema) is None:
        return False
    lavori = lavori_in_attesa(root)
    temi_validi = [l["tema"] for l in lavori]
    if tema not in temi_validi:
        return False
    ok_dir = Path(root) / "runs" / "revisioni"
    ok_dir.mkdir(parents=True, exist_ok=True)
    _file_ok(root, tema).touch()
    return True
