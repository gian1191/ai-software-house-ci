"""Ordini fermi («Servizi non pronti» o esito non registrato) fuori dalla fila: superati si archiviano, gli altri si rimettono in fila (max 2 per giro)."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

from tools import percorso_sicuro, pulizia_fila
from tools.fila_casa import nome_ordine
from tools.percorsi_ordini import cartella_ordini

PER_GIRO = 2
CONOSCIUTI = ("approvat", "non serve più", "interrott")


def ultimi_finiti(righe_stato: list[str]) -> dict[str, str]:
    """nome -> dettaglio dell'ultima riga di quel nome, solo se è «finito»."""
    ultime: dict[str, str] = {}
    for riga in righe_stato:
        nome, due_punti, resto = riga.partition(":")
        if due_punti:
            ultime[nome.strip()] = resto.strip()
    return {n: r for n, r in ultime.items() if r.startswith("finito")}


def e_fermo(dettaglio: str) -> bool:
    """«Servizi non pronti» oppure nessun esito riconoscibile (le stesse frasi che mostra l'ufficio)."""
    testo = dettaglio.lower()
    return "servizi non pronti" in testo or not any(p in testo for p in CONOSCIUTI)


def nomi_in_fila(fila: Path) -> set[str]:
    """Nomi degli ordini scritti in fila, anche quelli commentati."""
    if not fila.is_file():
        return set()
    nomi = set()
    for riga in fila.read_text(encoding="utf-8").splitlines():
        testo = riga.strip().lstrip("#").strip()
        if testo.endswith(".txt") or ".txt " in testo:
            nomi.add(nome_ordine(testo.split()[0]))
    return nomi


def file_ordine(cartella: Path, nome: str) -> Path | None:
    for f in sorted(cartella.rglob("*.txt")):
        if nome_ordine(f.relative_to(cartella).as_posix()) == nome:
            return f
    return None


def piano(cartella: Path, leggi) -> tuple[list[tuple[str, str]], list[str]]:
    """([(nome, motivo) da archiviare], [percorsi da rimettere in fila, max PER_GIRO])."""
    stato = cartella / "fila-stato.txt"
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    in_fila = nomi_in_fila(cartella / "fila.txt")
    superati: list[tuple[str, str]] = []
    rimettere: list[str] = []
    for nome, dettaglio in ultimi_finiti(righe).items():
        if nome in in_fila or not e_fermo(dettaglio):
            continue
        file = file_ordine(cartella, nome)
        if file is None:
            superati.append((nome, "il file dell'ordine non c'è più"))
            continue
        fatto, motivo = pulizia_fila.gia_in_main(file.read_text(encoding="utf-8"), leggi)
        if fatto:
            superati.append((nome, motivo))
        elif len(rimettere) < PER_GIRO:
            try:
                percorso_sicuro.dentro(file, cartella)
            except ValueError:
                continue
            rimettere.append(file.relative_to(cartella).as_posix())
    return superati, rimettere


def passo(cwd: Path, oggi: str, applica: bool = False, leggi=None, esegui=subprocess.run) -> list[str]:
    """Righe di rapporto. Con applica: archivia i superati (copia in archivio-ordini-inutili-OGGI, riga «non serve più») e rimette in fila gli altri."""
    cartella = cartella_ordini(cwd / "runs")
    leggi = leggi or pulizia_fila._leggi_da_main(cwd, esegui)
    superati, rimettere = piano(cartella, leggi)
    righe = [f"{'Archivio' if applica else 'Archiverei'} l'ordine {n} (non serve più): {m}." for n, m in superati]
    righe += [f"{'Rimetto' if applica else 'Rimetterei'} in fila l'ordine {p}." for p in rimettere]
    if applica:
        _applica(cartella, oggi, superati, rimettere)
    return righe


def _applica(cartella: Path, oggi: str, superati: list[tuple[str, str]], rimettere: list[str]) -> None:
    """Archivia gli ordini superati e rimette in fila gli altri."""
    adesso = time.strftime("%Y-%m-%d %H:%M:%S")
    archivio = cartella / f"archivio-ordini-inutili-{oggi}"
    for nome, motivo in superati:
        file = file_ordine(cartella, nome)
        if file is not None:
            destinazione = percorso_sicuro.dentro(archivio / file.relative_to(cartella), archivio)
            destinazione.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, destinazione)
            file.unlink()
        with open(cartella / "fila-stato.txt", "a", encoding="utf-8") as scritto:
            scritto.write(f"{nome}: finito {adesso} non serve più: {motivo}\n")
    if rimettere:
        fila = percorso_sicuro.dentro(cartella / "fila.txt", cartella)
        with open(fila, "a", encoding="utf-8") as scritto:  # si aggiunge in fondo: il contenuto della fila non si rilegge
            scritto.write("\n# --- ordini fermi, rimessi in fila ---\n" + "\n".join(rimettere) + "\n")


if __name__ == "__main__":
    print("\n".join(passo(Path.cwd(), time.strftime("%Y%m%d"), applica=True)))
