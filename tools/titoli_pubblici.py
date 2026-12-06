"""Titoli in italiano semplice per PR, commit ed esecuzioni (run) sul repo copia pubblico.

Il titolo dice COSA contiene il lavoro, non un codice commit. Il repo copia è pubblico: niente cartelle utente,
email, indirizzi o nomi reali (il nome del titolare diventa «Titolare»). Se la frase non è sicura, si usa quella generica.
"""
import re

PROMOZIONE = "Promozione in main (automatica)"
GENERICO = "un lavoro della casa"
MASSIMO = 70
_TITOLARE = re.compile(r"\bTitolare\b", re.IGNORECASE)
_PERSONALE = re.compile(
    r"/Users/|/home/|~/|@\S+\.\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b|\.ts\.net|\b[0-9a-f]{12,}\b|https?://", re.IGNORECASE)


def pulita(frase: str, massimo: int = MASSIMO) -> str:
    """Una riga breve e sicura; vuota se contiene dati personali."""
    riga = _TITOLARE.sub("Titolare", " ".join((frase or "").split()))
    if not riga or _PERSONALE.search(riga):
        return ""
    return riga if len(riga) <= massimo else riga[: massimo - 1].rstrip() + "…"


def per_lavoro(oggetto: str) -> str:
    """«Verde per: …» con l'oggetto dell'ultimo commit del lavoro."""
    return f"Verde per: {pulita(oggetto) or GENERICO}"


def per_promozione(oggetto: str = "") -> str:
    """Titolo della promozione; l'oggetto (se sicuro) dice cosa contiene, ma solo nel messaggio del commit."""
    frase = pulita(oggetto)
    return f"{PROMOZIONE}: {frase}" if frase else PROMOZIONE
