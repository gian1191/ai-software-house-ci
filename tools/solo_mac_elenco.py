"""Elenco dei pezzi che funzionano solo sul Mac, con un tetto che può solo scendere."""
from __future__ import annotations

import sys
from pathlib import Path

PAROLE = (
    "osascript", "launchctl", "LaunchAgents", "Library/Logs", "sandbox-exec",
    "/opt/homebrew", "caffeinate", "pmset", "simctl", "terminal-notifier",
)
SEGNO_OK = "# solo-mac: ok"
ESTENSIONI = (".py", ".sh")
SALTA = {".git", ".venv", "venv", "node_modules", "__pycache__", "runs", "work"}
FILE_GUIDA = Path("docs/guida/pezzi-solo-mac.md")
FILE_TETTO = Path("tools/solo_mac_tetto.txt")


def trova(radice: Path) -> dict[str, list[int]]:
    """File (percorso relativo) → numeri di riga che nominano comandi solo-Mac; la cartella tests/ non conta."""
    radice = Path(radice)
    trovati: dict[str, list[int]] = {}
    for percorso in sorted(radice.rglob("*")):
        if percorso.suffix not in ESTENSIONI or not percorso.is_file():
            continue
        relativo = percorso.relative_to(radice)
        if relativo.parts[0] == "tests" or SALTA & set(relativo.parts):
            continue
        righe = []
        for numero, riga in enumerate(percorso.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if SEGNO_OK in riga:
                continue
            if any(parola in riga for parola in PAROLE):
                righe.append(numero)
        if righe:
            trovati[relativo.as_posix()] = righe
    return trovati


def tetto(radice: Path) -> int:
    """Il numero scritto in tools/solo_mac_tetto.txt (0 se manca)."""
    try:
        return int((Path(radice) / FILE_TETTO).read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return 0


def testo_guida(trovati: dict[str, list[int]]) -> str:
    righe = [
        "# Pezzi solo per Mac",
        "",
        "Qui c'è la lista dei punti della casa che parlano «la lingua del Mac» e che su un computer Linux (per esempio Oracle) non funzionerebbero.",
        "Il numero può solo scendere: un lavoro nuovo che ne aggiunge uno fa diventare rosse le prove.",
        "Un punto già messo dietro una scelta di sistema si segna con il commento `# solo-mac: ok` sulla stessa riga.",
        "",
        f"Totale: {len(trovati)} file.",
        "",
    ]
    for file, numeri in trovati.items():
        elenco = ", ".join(str(n) for n in numeri)
        righe.append(f"- `{file}`: righe {elenco}")
    return "\n".join(righe) + "\n"


def main(radice: Path | None = None) -> int:
    radice = Path(radice) if radice else Path(__file__).resolve().parent.parent
    trovati = trova(radice)
    destinazione = radice / FILE_GUIDA
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    destinazione.write_text(testo_guida(trovati), encoding="utf-8")
    print(len(trovati))
    return 0


if __name__ == "__main__":
    sys.exit(main())
