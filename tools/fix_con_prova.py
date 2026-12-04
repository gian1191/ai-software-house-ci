"""Una correzione di difetto deve portare la sua prova: se i commit dicono «correzione/fix» e nessun file di tests/ cambia, il land si ferma.

    python -m tools.fix_con_prova [base]      # base predefinita: origin/main
Una riga di commit con `senza-prova: <motivo>` esclude il controllo (motivo obbligatorio).
"""
from __future__ import annotations

import re
import subprocess
import sys

PAROLE_FIX = re.compile(r"^\s*(corregg\w*|correzione|fix(?:es|ed)?|rimedia\w*|ripara\w*|risolv\w*)\b", re.IGNORECASE)
ESENZIONE = re.compile(r"senza-prova:\s*\S+")
RIFERIMENTO = re.compile(r"^[\w./-]{1,100}$")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout


def titoli_fix(messaggi: list[str]) -> list[str]:
    """Titoli dei commit che dichiarano una correzione e non hanno l'esenzione."""
    return [m.splitlines()[0] for m in messaggi if m.strip() and PAROLE_FIX.match(m) and not ESENZIONE.search(m)]


def tocca_prove(file_toccati: list[str]) -> bool:
    return any(f.startswith("tests/") for f in file_toccati)


def controlla(messaggi: list[str], file_toccati: list[str]) -> list[str]:
    """Elenco dei titoli di correzione senza nessuna prova nel diff (vuoto se tutto a posto)."""
    fix = titoli_fix(messaggi)
    return fix if fix and not tocca_prove(file_toccati) else []


def main(base: str = "origin/main") -> int:
    if not RIFERIMENTO.match(base):
        print(f"riferimento non valido: {base}")
        return 2
    messaggi = _git("log", "--format=%B%x00", f"{base}..HEAD").split("\x00")
    file_toccati = _git("diff", "--name-only", f"{base}...HEAD").splitlines()
    senza = controlla(messaggi, file_toccati)
    if not senza:
        print("Correzioni con prova: ok.")
        return 0
    print("Una correzione deve portare la sua prova (un file in tests/) e la riga in docs/NRT.md.")
    for titolo in senza:
        print(f"  senza prova: {titolo}")
    print("(Eccezione motivata: nel messaggio del commit scrivi `senza-prova: <motivo>`.)")
    return 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
