"""Freno sui generatori automatici di ordini: mai un terzo ordine per un segnale che due ordini approvati non hanno cambiato.

Ogni generatore scrive il suo ordine con `scrivi_ordine`: se gli ultimi due ordini approvati dello stesso prefisso
erano nati dallo stesso segnale, il file non viene scritto e resta un avviso in runs/avvisi con notifica sul Mac.
Il freno si lascia quando il segnale cambia o quando il generatore chiama `azzera` (problema sparito).
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from tools import notifica_mac

REGISTRO = "freno-generatori.txt"
LIMITE = 2
_VARIABILE = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+Z?|\b[0-9a-f]{7,64}\b|\d+")


def firma(segnale: str) -> str:
    """Impronta del motivo, uguale se cambiano solo date, commit, numeri o l'ordine delle righe."""
    righe = sorted({_VARIABILE.sub("#", r).strip() for r in segnale.splitlines() if r.strip()})
    return hashlib.sha256("\n".join(righe).encode()).hexdigest()[:16]


def _righe(percorso: Path) -> list[str]:
    try:
        return percorso.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def _approvati(stato: list[str], nomi: set[str]) -> list[str]:
    """Ordini approvati tra `nomi`, dal meno al più recente."""
    trovati: list[str] = []
    for riga in stato:
        nome, _, resto = riga.partition(":")
        if nome in nomi and "finito" in resto and "✅ approvato" in resto:
            if nome in trovati:
                trovati.remove(nome)
            trovati.append(nome)
    return trovati


def frenato(cartella: Path, prefisso: str, segnale: str) -> bool:
    """Vero se gli ultimi due ordini approvati del prefisso avevano proprio questo segnale."""
    note = dict(r.split(" ", 1) for r in _righe(cartella / REGISTRO) if " " in r)
    nomi = {n for n in note if n.startswith(prefisso)}
    ultimi = _approvati(_righe(cartella / "fila-stato.txt"), nomi)[-LIMITE:]
    return len(ultimi) == LIMITE and all(note[n] == firma(segnale) for n in ultimi)


def notifica(testo: str, esegui=subprocess.run) -> None:
    """Notifica del Mac; niente se osascript manca. Il testo passa come argomento, mai dentro lo script."""
    try:
        notifica_mac.manda(["osascript", "-e", "on run argv", "-e",
                            'display notification (item 1 of argv) with title "Ai-Software-House"',
                            "-e", "end run", testo[:200]], esegui, check=False, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return


def _file_avviso(cartella: Path, prefisso: str) -> Path:
    return cartella.parent / "avvisi" / f"freno-{prefisso.strip('-')}.txt"


def scrivi_ordine(cartella: Path, nome: str, testo: str, prefisso: str, segnale: str, avvisa=notifica) -> bool:
    """Scrive l'ordine solo se il freno lo permette. Falso: niente ordine, avviso (notificato una volta sola)."""
    if Path(nome).name != nome or not nome.startswith(prefisso):
        raise ValueError(f"nome ordine non valido: {nome!r}")
    if frenato(cartella, prefisso, segnale):
        frase = (f"Freno: non creo un altro ordine «{prefisso}»: gli ultimi {LIMITE} approvati non hanno cambiato "
                 "il motivo che li ha fatti nascere. Serve guardare la causa.")
        avviso = _file_avviso(cartella, prefisso)
        contenuto = f"{frase}\nsegnale {firma(segnale)}\n{segnale}\n"
        if _righe(avviso) != contenuto.splitlines():
            avviso.parent.mkdir(parents=True, exist_ok=True)
            avviso.write_text(contenuto, encoding="utf-8")
            avvisa(frase)
        return False
    (cartella / nome).write_text(testo, encoding="utf-8")
    with (cartella / REGISTRO).open("a", encoding="utf-8") as registro:
        registro.write(f"{Path(nome).stem} {firma(segnale)}\n")
    return True


def azzera(cartella: Path, prefisso: str) -> None:
    """Il problema è sparito: la storia del prefisso non conta più."""
    righe = _righe(cartella / REGISTRO)
    restano = [r for r in righe if not r.startswith(prefisso)]
    if restano != righe:
        (cartella / REGISTRO).write_text("".join(f"{r}\n" for r in restano), encoding="utf-8")
    _file_avviso(cartella, prefisso).unlink(missing_ok=True)
