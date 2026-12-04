"""Pulizia della fila: toglie gli ordini il cui lavoro è già in main (con copia di sicurezza). Di base mostra soltanto."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

from tools import pulizia_automatica
from tools.ramo_base import ramo_base, riferimento
from tools.percorsi_ordini import cartella_ordini

PREFISSI_NUOVO = ("FILE NUOVO", "File nuovo")
INIZIO, MEZZO, FINE = "<<<<<<< SEARCH", "=======", ">>>>>>> REPLACE"


def _percorso_dopo_prefisso(riga: str) -> str:
    resto = riga
    for prefisso in PREFISSI_NUOVO:
        if riga.startswith(prefisso):
            resto = riga[len(prefisso):]
            break
    parole = resto.replace("`", " ").replace(":", " ").split()
    percorso = parole[0].rstrip(".,;") if parole else ""
    return percorso if "/" in percorso and "." in percorso.rsplit("/", 1)[-1] else ""


def leggi_ordine(testo: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    """File nuovi che l'ordine crea e blocchi (file, cerca, sostituisci) con «cerca» non vuoto."""
    nuovi: list[str] = []
    blocchi: list[tuple[str, str, str]] = []
    righe = testo.splitlines()
    i = 0
    while i < len(righe):
        riga = righe[i].strip()
        if riga.startswith(PREFISSI_NUOVO):
            percorso = _percorso_dopo_prefisso(riga)
            if percorso and percorso not in nuovi:
                nuovi.append(percorso)
        elif riga.startswith("FILE:") and i + 1 < len(righe) and righe[i + 1].strip() == INIZIO:
            file = riga[5:].replace("`", " ").split()[0] if riga[5:].split() else ""
            cerca: list[str] = []
            sostituisci: list[str] = []
            parte = cerca
            i += 2
            while i < len(righe) and righe[i].strip() != FINE:
                if righe[i].strip() == MEZZO:
                    parte = sostituisci
                else:
                    parte.append(righe[i])
                i += 1
            if file and "\n".join(cerca).strip():
                blocchi.append((file, "\n".join(cerca), "\n".join(sostituisci)))
        i += 1
    return nuovi, blocchi


def gia_in_main(testo: str, leggi: Callable[[str], str | None]) -> tuple[bool, str]:
    """Vero solo se tutto quello che l'ordine doveva fare si vede in main. Nel dubbio dice no."""
    nuovi, blocchi = leggi_ordine(testo)
    if not nuovi and not blocchi:
        return False, "non so dire se è già fatto"
    for percorso in nuovi:
        if leggi(percorso) is None:
            return False, f"il file {percorso} non è ancora in main"
    for file, _cerca, sostituisci in blocchi:
        contenuto = leggi(file)
        togli = not sostituisci.strip()
        if contenuto is None or (togli and _cerca.strip() in contenuto) or (not togli and sostituisci.strip() not in contenuto):
            return False, f"la modifica a {file} non è ancora in main"
    return True, "i file e le modifiche dell'ordine sono già in main"


def _leggi_da_main(cwd: Path, esegui=subprocess.run) -> Callable[[str], str | None]:
    esegui(["git", "fetch", "-q", "origin", ramo_base()], cwd=str(cwd), capture_output=True, text=True)

    def leggi(percorso: str) -> str | None:
        esito = esegui(["git", "show", f"{riferimento()}:{percorso}"], cwd=str(cwd), capture_output=True, text=True)
        return esito.stdout if esito.returncode == 0 else None
    return leggi


def da_togliere(cartella: Path, leggi: Callable[[str], str | None]) -> list[tuple[str, str]]:
    """(riga della fila, motivo) per gli ordini già in main. Le righe commentate e gli ordini mancanti si lasciano."""
    fila = cartella / "fila.txt"
    if not fila.is_file():
        return []
    trovati: list[tuple[str, str]] = []
    viste: set[str] = set()
    for riga in fila.read_text(encoding="utf-8").splitlines():
        nome = riga.strip()
        if not nome or nome.startswith("#") or nome in viste:
            continue
        viste.add(nome)
        file = cartella / nome
        if not file.is_file() or not file.resolve().is_relative_to(cartella.resolve()):
            continue
        fatto, motivo = gia_in_main(file.read_text(encoding="utf-8"), leggi)
        if fatto:
            trovati.append((nome, motivo))
    return trovati


def _dentro_cartella(cartella: Path, nome: str) -> Path | None:
    """Percorso del file `nome` solo se, risolto, resta dentro `cartella`; altrimenti None (niente «../» né percorsi assoluti)."""
    base = cartella.resolve()
    try:
        percorso = (base / nome).resolve()
    except (OSError, ValueError):
        return None
    return percorso if percorso != base and percorso.is_relative_to(base) else None


def _applica(cartella: Path, nomi: set[str], oggi: str) -> set[str]:
    """Copia gli ordini nell'archivio, poi li toglie dalla fila (riletta adesso) e cancella i file. Ritorna quelli tolti."""
    archivio = cartella / f"archivio-ordini-inutili-{oggi}"
    fila = cartella / "fila.txt"
    archivio.mkdir(exist_ok=True)
    copia_fila = archivio / "fila.prima-pulizia.txt"
    if not copia_fila.exists():
        shutil.copy2(fila, copia_fila)
    copiati: set[str] = set()
    for nome in nomi:
        origine = _dentro_cartella(cartella, nome)
        destinazione = _dentro_cartella(archivio, nome)
        if origine is None or destinazione is None:
            continue
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origine, destinazione)
        copiati.add(nome)
    righe = fila.read_text(encoding="utf-8").split("\n")
    nuove = [r for r in righe if r.strip() not in copiati]
    temporaneo = str(fila) + ".nuova"
    with open(temporaneo, "w", encoding="utf-8") as scritto:
        scritto.write("\n".join(nuove))
    os.replace(temporaneo, fila)
    for nome in copiati:
        origine = _dentro_cartella(cartella, nome)
        if origine is not None:
            origine.unlink(missing_ok=True)
    return copiati


def passo(cwd: Path, oggi: str, applica: bool = False, leggi=None, esegui=subprocess.run, registra=None) -> list[str]:
    """Righe «Toglierei/Tolgo l'ordine X dalla fila: motivo.». Con applica archivia, toglie dalla fila e cancella."""
    cartella = cartella_ordini(cwd / "runs")
    if leggi is None:
        leggi = _leggi_da_main(cwd, esegui)
    from tools import fila_ordini_successori
    trovati = da_togliere(cartella, leggi)
    gia = {nome for nome, _ in trovati}
    trovati += [t for t in fila_ordini_successori.da_togliere(cartella) if t[0] not in gia]
    if not trovati:
        return []
    if not applica:
        return [f"Toglierei l'ordine {nome} dalla fila: {motivo}." for nome, motivo in trovati]
    tolti = _applica(cartella, {nome for nome, _ in trovati}, oggi)
    righe = [f"Tolgo l'ordine {nome} dalla fila: {motivo} (copia in archivio-ordini-inutili-{oggi})."
             for nome, motivo in trovati if nome in tolti]
    (registra or (lambda r: pulizia_automatica.registra(cwd, r)))(righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Toglie dalla fila gli ordini già in main")
    parser.add_argument("--esegui", action="store_true", help="Li toglie davvero (con copia di sicurezza)")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Nessun ordine da togliere.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
