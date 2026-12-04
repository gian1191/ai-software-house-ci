"""Giro settimanale: quanti commit di codice sono entrati in main senza toccare i documenti.

Uso (da un job esterno, una volta a settimana): python -m tools.doc_giro_settimanale
Se i commit senza documenti sono più di SOGLIA scrive runs/doc-in-ritardo.txt; altrimenti toglie il file.
Non usa modelli né rete e finisce sempre con esito 0.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools import doc_obbligatoria

SOGLIA = 3
GIORNI = 7
FILE = Path("runs") / "doc-in-ritardo.txt"


def commit_senza_documenti(radice: Path, giorni: int = GIORNI) -> list[str]:
    """«hash titolo» dei commit degli ultimi giorni che cambiano codice senza i due documenti."""
    try:
        esito = subprocess.run(
            ["git", "log", f"--since={int(giorni)}.days", "--no-merges", "--format=@@%h %s", "--name-only"],
            cwd=radice, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    trovati: list[str] = []
    titolo: str | None = None
    file: list[str] = []
    for riga in esito.stdout.splitlines() + ["@@"]:
        if riga.startswith("@@"):
            if titolo and doc_obbligatoria.manca_documentazione(file):
                trovati.append(titolo)
            titolo, file = riga[2:], []
        elif riga.strip():
            file.append(riga.strip())
    return [t for t in trovati if t]


def giro(radice: Path) -> list[str]:
    radice = Path(radice)
    trovati = commit_senza_documenti(radice)
    destinazione = radice / FILE
    if len(trovati) > SOGLIA:
        destinazione.parent.mkdir(exist_ok=True)
        destinazione.write_text(
            f"Documentazione in ritardo: {len(trovati)} commit degli ultimi {GIORNI} giorni cambiano il codice senza i documenti:\n"
            + "\n".join(f"- {t}" for t in trovati) + "\n", encoding="utf-8")
    elif destinazione.is_file():
        destinazione.unlink()
    return trovati


def main(argv: list[str]) -> int:
    trovati = giro(Path.cwd())
    print(f"{len(trovati)} commit senza documenti negli ultimi {GIORNI} giorni" + (f": vedi {FILE}" if len(trovati) > SOGLIA else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
