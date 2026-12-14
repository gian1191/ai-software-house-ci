"""Titoli in italiano semplice per PR, commit ed esecuzioni (run) sul repo copia pubblico.

Il titolo dice COSA contiene il lavoro, non un codice commit. Il repo copia è pubblico: niente cartelle utente,
email, indirizzi o nomi reali (il nome del titolare diventa «Titolare»). Se la frase non è sicura, si usa quella generica.

Lavori riservati (ordine G11): un titolo con il segno «Per (riservato): …» non esce mai dal progetto privato.
Serve per le riparazioni di sicurezza non ancora pubblicate: nella copia si legge solo «un lavoro della casa».
"""
import re

from tools import pubblico_scanner

PROMOZIONE = "Promozione in main (automatica)"
GENERICO = "un lavoro della casa"
MASSIMO = 100
_TITOLARE = re.compile(r"\bTitolare\b", re.IGNORECASE)
_PERSONALE = re.compile(
    r"/Users/|/home/|~/|@\S+\.\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b|\.ts\.net|\b[0-9a-f]{12,}\b|https?://", re.IGNORECASE)
# Il segno di un lavoro riservato: «Per (riservato):». Maiuscole e spazi non contano; vale anche con parole davanti
# («Unisce la PR 12: Per (riservato): …»). La parola «riservato» da sola, in mezzo a una frase, non è il segno.
_RISERVATO = re.compile(r"(?<!\w)per\s*\(\s*riservato\s*\)\s*:", re.IGNORECASE)


def riservato(oggetto: str) -> bool:
    """Vero se il titolo porta il segno «Per (riservato): …»: quel lavoro nella copia pubblica non si racconta."""
    return bool(_RISERVATO.search(oggetto or ""))


def pulita(frase: str, massimo: int = MASSIMO) -> str:
    """Una riga breve e sicura; vuota se contiene dati personali o se il lavoro è riservato."""
    riga = _TITOLARE.sub("Titolare", " ".join((frase or "").split()))
    if not riga or riservato(riga) or _PERSONALE.search(riga) or _caso_dello_scanner(riga):
        return ""
    return _intera(riga, massimo)


def _caso_dello_scanner(riga: str) -> bool:
    """K81: le regole fisse dello scanner della copia pubblica. Le parole private (file sul Mac) le guarda il portiere
    in pubblico_giro.titolo_sicuro, da cui passa ogni titolo prima di andare nella copia: qui non si rilegge niente."""
    return any(True for _ in pubblico_scanner.casi_nel_testo(riga, "titolo", {}))


def _intera(riga: str, massimo: int) -> str:
    """Mai «…» né parole spezzate: se la frase è troncata o troppo lunga si torna all'ultimo punto, virgola o parola intera."""
    troncata = riga.endswith(("…", "..."))
    riga = riga.rstrip("….").rstrip()
    if len(riga) <= massimo and not troncata:
        return riga
    if len(riga) <= massimo:
        return _senza_coda(riga)
    taglio = riga[:massimo] if len(riga) > massimo else riga
    if len(riga) > massimo and riga[massimo] != " ":
        taglio = taglio.rsplit(" ", 1)[0]  # niente parola a metà
    for sep in (". ", "; ", ": ", ", ", " - "):  # meglio finire a una pausa naturale se resta una frase di senso
        testa, trovato, _ = taglio.rpartition(sep)
        if trovato and len(testa) >= massimo // 3:
            return testa.rstrip()
    return _senza_coda(taglio)


_CODA = {"di", "a", "da", "in", "con", "su", "per", "tra", "fra", "e", "o", "che", "un", "una", "uno", "il", "lo", "la",
         "i", "gli", "le", "del", "della", "dello", "dei", "delle", "al", "alla", "nel", "nella", "sul", "sulla", "come"}


def _senza_coda(riga: str) -> str:
    """Toglie le parole che da sole lasciano la frase a metà («…un testo JSON di»)."""
    parole = riga.rstrip(" ,;:-").split(" ")
    while len(parole) > 3 and parole[-1].lower() in _CODA:
        parole.pop()
    return " ".join(parole).rstrip(" ,;:-")


def per_lavoro(oggetto: str) -> str:
    """«Verde per: …» con l'oggetto dell'ultimo commit del lavoro; per un lavoro riservato solo la frase generica."""
    frase = pulita(oggetto)
    if frase[:5].lower() == "per: ":  # il titolo della PR privata dice già lo scopo: «Verde per: leggere i dati…»
        frase = frase[5:]
    return f"Verde per: {frase or GENERICO}"


def per_promozione(oggetto: str = "") -> str:
    """Titolo della promozione; l'oggetto (se sicuro e non riservato) dice cosa contiene, ma solo nel messaggio del commit."""
    frase = pulita(oggetto)
    return f"{PROMOZIONE}: {frase}" if frase else PROMOZIONE
