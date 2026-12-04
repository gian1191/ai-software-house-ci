"""Che fine fanno gli ordini archiviati che nessuno riprende. Solo lettura e rapporto, nessuna cancellazione."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from tools.archivio_destino_regole import FATTO, bocciature, decidi
from tools.fila_casa import nome_ordine

FILE_NUOVO = re.compile(r"^\s*FILE NUOVO:\s*(\S+)", re.MULTILINE)
SPEZZATO = "-spezzato"
NEUTRO = "pezzo"  # nome passato alle regole per un pezzo già spezzato: è piccolo, contano solo le bocciature vere
ELENCHI = ("righe-tolte-dalla-fila.txt", "ordini-successivi-ancora-in-fila.txt")  # liste, non ordini
LEGGIMI = "LEGGIMI.md"
TITOLO_SUPERATI = "## Già fatti in main o superati"


def file_nuovi(testo: str) -> list[str]:
    """Percorsi delle righe «FILE NUOVO: <percorso>», senza doppioni."""
    trovati = (p.strip("`").rstrip(".,;:`") for p in FILE_NUOVO.findall(testo))
    return list(dict.fromkeys(p for p in trovati if p))


def _leggi(percorso: Path) -> str:
    try:
        return percorso.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def superati(cartella: Path) -> set[str]:
    """Ordini elencati nel LEGGIMI dell'archivio tra i «già fatti in main o superati»."""
    trovati: set[str] = set()
    dentro = False
    for riga in _leggi(cartella / LEGGIMI).splitlines():
        if riga.startswith("## "):
            dentro = riga.startswith(TITOLO_SUPERATI)
        elif dentro and riga.startswith("- "):
            trovati.add(riga[2:].strip().strip("`"))
    return trovati


def destino_ordine(percorso: Path, file_in_main: set[str], righe_stato: list[str],
                   nome: str | None = None) -> tuple[str, str]:
    """(destino, perché) di un ordine. `nome` è quello del file di stato (per le sottocartelle)."""
    ordine = nome or percorso.stem
    testo = _leggi(percorso)
    nuovi = file_nuovi(testo)
    presenti = [p for p in nuovi if p in file_in_main]
    tentativi = bocciature(ordine, righe_stato)
    destino, perche = decidi({
        "fatto": "i file nuovi sono già in main" if nuovi and len(presenti) == len(nuovi) else "",
        "in_fila": False,
        "testo": testo,
        "ordine": NEUTRO if SPEZZATO in ordine else ordine,
        "patch": "",
        "righe_stato": righe_stato,
        "gia_rifatto": False,
        "tentativi": tentativi,
    })
    if destino != FATTO and presenti:
        perche += f" (parziale: {len(presenti)} file nuovi su {len(nuovi)} già in main)"
    return destino, perche


def rapporto(cartella: Path, file_in_main: set[str], righe_stato: list[str]) -> list[tuple[str, str, str]]:
    """(ordine relativo, destino, perché) di tutti gli ordini .txt della cartella, in ordine di nome."""
    righe = []
    gia_superati = superati(cartella)
    for file in cartella.rglob("*.txt"):
        relativo = file.relative_to(cartella).as_posix()
        if relativo in ELENCHI:
            continue
        if relativo in gia_superati:
            righe.append((relativo, FATTO, "è nell'elenco dei già fatti o superati dell'archivio"))
            continue
        righe.append((relativo, *destino_ordine(file, file_in_main, righe_stato, nome_ordine(relativo))))
    return sorted(righe)


def totali(righe: list[tuple[str, str, str]]) -> str:
    conti = Counter(destino for _, destino, _ in righe)
    dettaglio = ", ".join(f"{d}: {n}" for d, n in sorted(conti.items()))
    return f"Totale: {len(righe)}" + (f" ({dettaglio})" if dettaglio else "")


def scrivi_rapporto(righe: list[tuple[str, str, str]], percorso: Path) -> None:
    """Tabella markdown (ordine | destino | perché) con la riga dei totali."""
    testo = ["| ordine | destino | perché |", "|---|---|---|"]
    testo += [f"| {ordine} | {destino} | {perche} |" for ordine, destino, perche in righe]
    testo += ["", totali(righe)]
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text("\n".join(testo) + "\n", encoding="utf-8")
