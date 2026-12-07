"""Un ordine che cita come «già in main» dei file che sul ramo di lavoro non ci sono non deve partire."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tools import ramo_base

_FRASE_GIA_IN_MAIN = re.compile(r"già\s+(?:in|nel)\s+main", re.IGNORECASE)
_PAROLA = re.compile(r"[\w./-]+")
_ESTENSIONI = (".py", ".js", ".html", ".sh", ".json", ".txt", ".md", ".css", ".svg")
_SEPARATORI = re.compile(r"[;\n]|\.\s")
# La casa scrive i file da creare in più modi, con maiuscole o minuscole:
# «FILE NUOVO: x.py», «FILE NUOVO `x.py`, con questo contenuto», «file NUOVO x.py»,
# «file NUOVI x.py e y.css» (anche con virgole) e «nuovo file x.py».
# Un percorso è il tratto più lungo di caratteri [\w./-] che finisce con «.estensione» (come «[\w./-]+\.\w+» di prima).
# S13: la ricerca è in più passi senza ripetizioni che si sovrappongono, così un testo lungo non la rallenta.
_LETTERE = re.compile(r"\w+")
_INNESCO = re.compile(r"FILE NUOV[OI]|nuovo file", re.IGNORECASE)
_PRIMA_DI_UNO = [  # nell'ordine in cui si provano: dopo uno di questi viene subito il percorso
    re.compile(r"FILE NUOVO:\s*`?", re.IGNORECASE),
    re.compile(r"FILE NUOVO\s*`", re.IGNORECASE),
    re.compile(r"FILE NUOVO\s+", re.IGNORECASE),
    re.compile(r"nuovo file\s+`?", re.IGNORECASE),
]
_PRIMA_DELL_ELENCO = re.compile(r"FILE NUOVI:?\s+", re.IGNORECASE)
_TRA_DUE = re.compile(r"\s*,\s*|\s+e\s+", re.IGNORECASE)
# Solo la forma «FILE NUOVO:» maiuscola chiude la parte da leggere: le altre forme non tagliano la frase.
_INIZIO_FILE_NUOVI = re.compile(r"FILE NUOVO(?::\s*`?|\s*`)")


def ramo_di_lavoro(radice: Path, configurato: str | None = None) -> str | None:
    """Il ramo da cui la casa fa partire il lavoro: è lì che vanno cercati i file di un ordine."""
    return ramo_base.scelto(configurato, radice)


def presente(radice: Path, percorso: str, ramo: str | None = None) -> bool:
    """Vero se il percorso c'è sul ramo di lavoro (origin/<ramo>); senza quel ramo si guarda la cartella."""
    if ramo and _git(radice, "rev-parse", "--verify", "-q", f"origin/{ramo}"):
        return _git(radice, "cat-file", "-e", f"origin/{ramo}:{percorso}")
    return (radice / percorso).exists()


def _git(radice: Path, *argomenti: str) -> bool:
    return subprocess.run(["git", *argomenti], cwd=str(radice), capture_output=True, check=False).returncode == 0


def percorsi_dati_per_presenti(testo: str) -> list[str]:
    """Percorsi che l'ordine dichiara «già in main», senza doppioni, nell'ordine in cui compaiono.

    Si guarda a ogni frase (divisa da ; a capo o punto+spazio); le frasi con «già in main» contano.
    I blocchi dopo «FILE NUOVO:» sono file da creare, non da trovare.
    """
    prima_dei_file_nuovi = _INIZIO_FILE_NUOVI.split(testo, maxsplit=1)[0]
    trovati: list[str] = []
    for frase in _SEPARATORI.split(prima_dei_file_nuovi):
        if not _FRASE_GIA_IN_MAIN.search(frase):
            continue
        for parola in _PAROLA.findall(frase):
            percorso = parola.rstrip(".")
            if "/" in percorso and percorso.endswith(_ESTENSIONI) and percorso not in trovati:
                trovati.append(percorso)
    return trovati


def file_mancanti(testo: str, radice: Path, ramo: str | None = None) -> list[str]:
    """Dei file dichiarati «già in main», quelli che non esistono sul ramo di lavoro."""
    return [p for p in percorsi_dati_per_presenti(testo) if not presente(radice, p, ramo)]


def _fine_percorso(testo: str, inizio: int) -> int | None:
    """Dove finisce il percorso che comincia in `inizio` (il più lungo possibile), o None se lì non ce n'è uno."""
    tratto = _PAROLA.match(testo, inizio)
    if not tratto:
        return None
    punto = testo.rfind(".", inizio + 1, tratto.end() - 1)  # il punto non può essere il primo carattere
    while punto != -1:
        lettere = _LETTERE.match(testo, punto + 1)
        if lettere:
            return lettere.end()
        punto = testo.rfind(".", inizio + 1, punto)
    return None


def _elenco(testo: str, inizio: int) -> tuple[int, list[str]]:
    """I percorsi di «FILE NUOVI a.py, `b.py` e c.py» a partire da `inizio`, e dove finisce l'elenco."""
    percorsi: list[str] = []
    while True:
        primo = inizio + testo.startswith("`", inizio)
        fine = _fine_percorso(testo, primo)
        if fine is None:
            return inizio, percorsi
        percorsi.append(testo[primo:fine])
        fine += testo.startswith("`", fine)
        tra = _TRA_DUE.match(testo, fine)
        inizio = tra.end() if tra else fine


def _prova(testo: str, dove: int) -> tuple[int, list[str]] | None:
    """Se in `dove` comincia un «FILE NUOVO …»/«FILE NUOVI …»/«nuovo file …» con un percorso: (fine, percorsi)."""
    for prima in _PRIMA_DI_UNO:
        trovato = prima.match(testo, dove)
        if trovato and (fine := _fine_percorso(testo, trovato.end())) is not None:
            return fine, [testo[trovato.end():fine]]
    trovato = _PRIMA_DELL_ELENCO.match(testo, dove)
    if trovato:
        fine, percorsi = _elenco(testo, trovato.end())
        if percorsi:
            return fine, percorsi
    return None


def file_nuovi(testo: str) -> list[str]:
    """Percorsi che l'ordine chiede di creare («FILE NUOVO»), senza doppioni."""
    trovati: list[str] = []
    dove = 0
    while innesco := _INNESCO.search(testo, dove):
        esito = _prova(testo, innesco.start())
        if esito is None:
            dove = innesco.start() + 1
            continue
        dove, percorsi = esito
        trovati += [p for p in dict.fromkeys(percorsi) if p not in trovati]
    return trovati


def gia_fatto(testo: str, radice: Path, ramo: str | None = None) -> bool:
    """True se l'ordine crea solo file che esistono già sul ramo di lavoro: non c'è più niente da fare."""
    nuovi = file_nuovi(testo)
    return bool(nuovi) and all(presente(radice, p, ramo) for p in nuovi)
