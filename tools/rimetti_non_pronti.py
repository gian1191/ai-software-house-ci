"""Rimette in fila a pochi per volta gli ordini «Servizi non pronti»: prima li mette in pausa, poi ne libera 2 per giro."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from tools import notifica_mac as invio, percorso_sicuro, pulizia_non_pronti
from tools.fila_casa import nome_ordine
from tools.percorsi_ordini import cartella_ordini

PAUSA = " (IN PAUSA non pronti)"
PER_GIRO = 2


def righe_attive(righe: list[str]) -> list[str]:
    return [r.strip() for r in righe if r.strip() and not r.strip().startswith("#")]


def metti_in_pausa(righe: list[str], righe_stato: list[str]) -> tuple[list[str], list[str]]:
    """Commenta con «# … (IN PAUSA non pronti)» gli ordini attivi il cui ultimo esito è «non pronti». Ritorna (righe, messi in pausa)."""
    esiti = pulizia_non_pronti.ultimi_esiti(righe_stato)
    nuove, messi = [], []
    for riga in righe:
        nome = riga.strip()
        if nome and not nome.startswith("#") and pulizia_non_pronti.NON_PRONTI in esiti.get(nome_ordine(nome), ""):
            nuove.append(f"# {nome}{PAUSA}")
            messi.append(nome)
        else:
            nuove.append(riga)
    return nuove, messi


def libera(righe: list[str], quanti: int = PER_GIRO) -> tuple[list[str], list[str]]:
    """Toglie il # a `quanti` ordini in pausa (i primi della fila). Ritorna (righe, liberati)."""
    nuove: list[str] = []
    liberati: list[str] = []
    for riga in righe:
        if len(liberati) < quanti and riga.startswith("# ") and riga.endswith(PAUSA):
            nome = riga[2:-len(PAUSA)].strip()
            nuove.append(nome)
            liberati.append(nome)
        else:
            nuove.append(riga)
    return nuove, liberati


def pr_aperte(cwd: Path, esegui=subprocess.run) -> int | None:
    try:
        esito = esegui(["gh", "pr", "list", "--state", "open", "--json", "number", "--limit", "100", "-q", "length"],
                       cwd=str(cwd), capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return int(esito.stdout.strip()) if esito.returncode == 0 and esito.stdout.strip().isdigit() else None


def notifica_mac(testo: str, esegui=subprocess.run) -> None:
    try:
        invio.manda(["osascript", "-e", f'display notification {_tra_virgolette(testo)} with title "Ai-Software-House"'],
                    esegui, capture_output=True, text=True)
    except FileNotFoundError:
        pass


def _tra_virgolette(testo: str) -> str:
    return '"' + testo.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _scrivi(cartella: Path, righe: list[str]) -> None:
    fila = cartella / "fila.txt"
    copia = cartella / "fila.txt.prima-non-pronti"
    if not copia.exists():
        shutil.copy2(fila, copia)
    temporaneo = str(fila) + ".nuova"
    with open(temporaneo, "w", encoding="utf-8") as scritto:
        scritto.write("\n".join(righe))
    os.replace(temporaneo, fila)


def giro(cwd: Path, pausa: bool = False, esegui_scrittura: bool = False, aperte=None, notifica=notifica_mac) -> list[str]:
    """Un giro. Senza esegui_scrittura dice soltanto cosa farebbe."""
    cartella = cartella_ordini(cwd / "runs")
    fila = percorso_sicuro.dentro(cartella / "fila.txt", cwd)
    if not fila.is_file():
        return ["Nessuna fila."]
    righe = fila.read_text(encoding="utf-8").split("\n")
    stato = cartella / "fila-stato.txt"
    righe_stato = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    messaggi: list[str] = []
    if pausa:
        righe, messi = metti_in_pausa(righe, righe_stato)
        messaggi += [f"Metto in pausa {n}." for n in messi]
    numero = (aperte or (lambda: pr_aperte(cwd)))()
    if not pausa and numero is not None and numero < 5:
        righe, liberati = libera(righe)
        messaggi += [f"Rimetto in fila {n}." for n in liberati]
        if liberati and esegui_scrittura:
            notifica(f"Rimessi in fila: {', '.join(liberati)}")
    if esegui_scrittura and messaggi:
        _scrivi(cartella, righe)
    return messaggi or ["Niente da fare."]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rimette in fila gli ordini «non pronti» 2 per giro")
    parser.add_argument("--pausa", action="store_true", help="Prima li mette tutti in pausa")
    parser.add_argument("--esegui", action="store_true", help="Scrive davvero in fila.txt (copia di sicurezza)")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    print("\n".join(giro(args.cwd.resolve(), args.pausa, args.esegui)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
