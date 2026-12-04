"""Cerca file di testo con problemi di codifica UTF-8 (byte non validi o BOM) e li elenca."""

from __future__ import annotations

import sys
from pathlib import Path

ESTENSIONI = {".py", ".js", ".json", ".md", ".txt", ".html", ".css", ".sh", ".properties", ".yml", ".yaml"}
CARTELLE_SALTATE = {".git", ".venv", "node_modules", "__pycache__", "runs", "work", "riferimenti", "skills-sorgenti"}
BOM = b"\xef\xbb\xbf"


def problema_file(file: Path) -> str | None:
    """Il motivo per cui un file non è UTF-8 pulito, o None se va bene (o non è un file di testo da controllare)."""
    if file.suffix.lower() not in ESTENSIONI or not file.is_file():
        return None
    dati = file.read_bytes()
    if dati.startswith(BOM):
        return "BOM all'inizio"
    try:
        dati.decode("utf-8")
    except UnicodeDecodeError as errore:
        return f"byte non UTF-8 alla posizione {errore.start}"
    return None


def problemi(cartella: Path) -> list[tuple[str, str]]:
    """Elenco di (percorso relativo, motivo) per i file con un problema di codifica."""
    radice = Path(cartella)
    trovati = []
    for file in sorted(radice.rglob("*")):
        relativo = file.relative_to(radice)
        if set(relativo.parts) & CARTELLE_SALTATE:
            continue
        motivo = problema_file(file)
        if motivo:
            trovati.append((str(relativo), motivo))
    return trovati


if __name__ == "__main__":
    elenco = problemi(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    for percorso, motivo in elenco:
        print(f"{percorso}: {motivo}")
    print(f"{len(elenco)} file con problemi di codifica")
    sys.exit(1 if elenco else 0)
