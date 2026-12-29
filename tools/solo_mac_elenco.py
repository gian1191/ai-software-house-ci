"""Elenco dei pezzi che funzionano solo sul Mac, con un tetto che può solo scendere."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools.workspace import lancia_git

PAROLE = (
    "osascript", "launchctl", "LaunchAgents", "Library/Logs", "sandbox-exec",
    "/opt/homebrew", "caffeinate", "pmset", "simctl", "terminal-notifier",
)
SEGNO_OK = "# solo-mac: ok"
ESTENSIONI_DI_PRIMA = (".py", ".sh")
ESTENSIONI = ESTENSIONI_DI_PRIMA + (".js", ".plist.esempio")
SALTA = {".git", ".venv", "venv", "node_modules", "__pycache__", "runs", "work"}
FILE_GUIDA = Path("docs/guida/pezzi-solo-mac.md")
FILE_TETTO = Path("tools/solo_mac_tetto.txt")


def trova(radice: Path) -> dict[str, list[int]]:
    """File (percorso relativo) → numeri di riga che nominano comandi solo-Mac; la cartella tests/ non conta."""
    radice = Path(radice)
    trovati: dict[str, list[int]] = {}
    for percorso in sorted(radice.rglob("*")):
        if not percorso.name.endswith(ESTENSIONI) or not percorso.is_file():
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


def leggi_conti(testo: str) -> tuple[int, dict[str, int]]:
    """Dal file del tetto: il totale dei file (prima riga) e le righe contate per ogni file.

    Il formato di prima ha solo il totale: i conti per file restano vuoti.
    """
    righe = testo.splitlines()
    try:
        totale = int(righe[0])
    except (ValueError, IndexError):
        return 0, {}
    conti = {}
    for riga in righe[1:]:
        file, _, numero = riga.rpartition(" ")
        if file and numero.isdigit():
            conti[file] = int(numero)
    return totale, conti


def _cresciuti(oggi: dict[str, int], prima: dict[str, int]) -> list[str]:
    detti = []
    for file, numero in sorted(oggi.items()):
        if file not in prima:
            detti.append(f"{file}: file nuovo nel conto")
        elif numero > prima[file]:
            detti.append(f"{file}: righe contate da {prima[file]} a {numero}")
    return detti


def problemi(radice: Path) -> list[str]:
    """Cosa è cresciuto nel progetto rispetto ai conti salvati (vuoto se niente)."""
    try:
        testo = (Path(radice) / FILE_TETTO).read_text(encoding="utf-8")
    except OSError:
        testo = ""
    oggi = {file: len(numeri) for file, numeri in trova(radice).items()}
    return _cresciuti(oggi, leggi_conti(testo)[1])


def peggiorati(salvato: str, sviluppo: str) -> list[str]:
    """Cosa il file del tetto di questo ramo ha alzato rispetto a quello di sviluppo."""
    totale, conti = leggi_conti(salvato)
    totale_prima, conti_prima = leggi_conti(sviluppo)
    if conti_prima:
        detti = _cresciuti(conti, conti_prima)
    else:
        # sviluppo ha ancora il formato di prima: il suo totale vale per i tipi di file che guardava
        nuovi = sum(1 for file in conti if not file.endswith(ESTENSIONI_DI_PRIMA))
        totale -= nuovi
        detti = []
        if len(conti) - nuovi > totale_prima:
            detti.append("troppi file: " + ", ".join(sorted(conti)))
    if totale > totale_prima:
        detti.append(f"tetto alzato da {totale_prima} a {totale}")
    return detti


def tetto_di_sviluppo(radice: Path) -> str | None:
    """Il file del tetto com'è in origin/sviluppo; None se git non riesce a leggerlo."""
    try:
        esito = lancia_git(Path(radice), "show", f"origin/sviluppo:{FILE_TETTO.as_posix()}", text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return esito.stdout if esito.returncode == 0 else None


def testo_guida(trovati: dict[str, list[int]]) -> str:
    righe = [
        "# Pezzi solo per Mac",
        "",
        "Qui c'è la lista dei punti della casa che parlano «la lingua del Mac» e che su un computer Linux (per esempio Oracle) non funzionerebbero.",
        "Il numero può solo scendere: un lavoro nuovo che ne aggiunge uno fa diventare rosse le prove.",
        "Si contano i file e anche le righe di ogni file, scritti in `tools/solo_mac_tetto.txt`: una riga in più in un file già contato è rossa.",
        "Alzare a mano quei numeri non basta: le prove li confrontano con quelli di `sviluppo`, quando git riesce a leggerli.",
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
    conti = {file: len(numeri) for file, numeri in trovati.items()}
    file_tetto = radice / FILE_TETTO
    salvati = leggi_conti(file_tetto.read_text(encoding="utf-8"))[1] if file_tetto.is_file() else {}
    cresciuti = _cresciuti(conti, salvati) if salvati else []
    if cresciuti:
        print("Non alzo i conti. Togli le righe nuove o segnale «# solo-mac: ok»:")
        print("\n".join(cresciuti))
        return 1
    file_tetto.parent.mkdir(parents=True, exist_ok=True)
    file_tetto.write_text("".join([f"{len(conti)}\n"] + [f"{f} {n}\n" for f, n in conti.items()]), encoding="utf-8")
    destinazione = radice / FILE_GUIDA
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    destinazione.write_text(testo_guida(trovati), encoding="utf-8")
    print(len(trovati))
    return 0


if __name__ == "__main__":
    sys.exit(main())
