"""Risposte più leggere per la pagina dell'ufficio (ordine U06).

Due risparmi, tutti e due chiesti dal browser con le sue intestazioni:
- «schiacciata» (gzip): se il browser dice `Accept-Encoding: gzip` e il corpo supera 1024 byte;
- «è uguale a prima» (stato 304): ogni corpo ha un'impronta (`ETag`); se il browser manda in
  `If-None-Match` l'impronta che ha già, non serve rimandare il corpo.

Uso:
    corpo, intestazioni = prepara(corpo, intestazioni_della_richiesta)
    # corpo None: rispondere 304 senza corpo. Altrimenti mandare `corpo` con quelle intestazioni.
"""
from __future__ import annotations

import gzip
import hashlib

SOGLIA = 1024   # sotto questa misura schiacciare non conviene
LIVELLO = 6     # quanto stringe gzip: 6 è il solito compromesso tra peso e tempo


def _valore(intestazioni, nome: str) -> str:
    """Il valore di un'intestazione della richiesta, comunque siano scritte maiuscole e minuscole."""
    for chiave, valore in intestazioni.items():
        if str(chiave).lower() == nome:
            return str(valore)
    return ""


def accetta_gzip(intestazioni) -> bool:
    """Vero se la richiesta dice che il browser sa leggere gzip (e non lo rifiuta con q=0)."""
    for voce in _valore(intestazioni, "accept-encoding").lower().split(","):
        nome, _, parametri = voce.partition(";")
        if nome.strip() != "gzip":
            continue
        peso = parametri.replace(" ", "").removeprefix("q=")
        try:
            return float(peso) > 0 if peso else True
        except ValueError:
            return True
    return False


def impronta(corpo: bytes) -> str:
    """L'ETag del corpo: cambia appena cambia un byte (16 cifre di sha256, tra virgolette)."""
    return '"' + hashlib.sha256(corpo).hexdigest()[:16] + '"'


def _stessa_impronta(intestazioni, etag: str) -> bool:
    chieste = {voce.strip().removeprefix("W/") for voce in _valore(intestazioni, "if-none-match").split(",")}
    return etag in chieste


def prepara(corpo: bytes, intestazioni_richiesta) -> tuple[bytes | None, dict[str, str]]:
    """Il corpo da mandare (schiacciato se conviene) e le intestazioni da aggiungere alla risposta.

    Se il browser ha già questa versione il corpo è None: vuol dire «rispondi 304, senza corpo»."""
    etag = impronta(corpo)
    mandato = corpo
    if len(corpo) > SOGLIA and accetta_gzip(intestazioni_richiesta):
        schiacciato = gzip.compress(corpo, compresslevel=LIVELLO, mtime=0)
        if len(schiacciato) < len(corpo):
            mandato = schiacciato
    compresso = mandato is not corpo
    # la versione schiacciata non è uguale byte per byte: la sua impronta è segnata «debole» (W/)
    intestazioni = {"ETag": ("W/" if compresso else "") + etag, "Vary": "Accept-Encoding"}
    if _stessa_impronta(intestazioni_richiesta, etag):
        return None, intestazioni
    if compresso:
        intestazioni["Content-Encoding"] = "gzip"
    intestazioni["Content-Length"] = str(len(mandato))
    return mandato, intestazioni
