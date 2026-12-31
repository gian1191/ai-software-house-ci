"""Testi semplici per Mac e Telegram: ogni avviso in tre righe, il riepilogo orario in una frase.

Schema fisso, pensato per chi non è tecnico:
  riga 1: com'è andata nelle prime parole (Pubblicato, NON pubblicato, In attesa, Serve te) e di cosa si parla
  riga 2: «Perché: …» in parole normali (se è andata bene, cosa succede adesso)
  riga 3: «Tu: niente» oppure l'azione precisa

Solo libreria standard: lo carica anche lo script ~/.house-notify/telegram_notifica.py (fuori dal repo) con il percorso
del file, quindi niente import di altri moduli della casa. Chi non riconosce un avviso lo lascia com'è nella riga 1.
"""
from __future__ import annotations

import re

NIENTE = "Tu: niente"
FARE = "Tu:"
CLAUDE = "niente, ci pensa Claude"
STATI = ("Pubblicato", "NON ", "In attesa", "Riuscito", "Serve te")  # prime parole di un titolo già semplice
MAX_RIGA = 140
MAX_INTERA = 1500  # promozione: l'elenco di cosa è entrato va detto tutto
_MARCHE = ("\nTu:", "\nCosa devi fare tu:")  # la seconda: script fuori dal repo


def _corta(testo: str, massimo: int = MAX_RIGA) -> str:
    testo = " ".join(testo.split())
    return testo if len(testo) <= massimo else testo[: massimo - 1].rstrip(" ,;:") + "…"


def _tema(nome: str) -> str:
    return nome.replace("-", " ").replace("_", " ").strip()


def _a_capo(testo: str) -> str:
    """Il testo può arrivare con «\\n» scritto in lettere (passa da uno script di notifica): lo riporto a capo vero."""
    return testo.replace("\\n", "\n")


def gia_semplice(testo: str) -> bool:
    return any(m in _a_capo(testo) for m in _MARCHE)


def tre_righe(titolo: str, perche: str, fare: str = NIENTE, massimo: int = MAX_RIGA) -> tuple[str, str]:
    """(riga 1, righe 2 e 3). La riga 1 comincia sempre con com'è andata."""
    riga_fare = fare if fare.startswith(FARE) else f"{FARE} {fare}"
    return _corta(titolo, massimo), f"{perche}\n{riga_fare}"


_MOTIVI = (
    ("documentazione non è aggiornata", "manca l'aggiornamento della documentazione"),
    ("prove di regola fallite", "un controllo sulle regole della casa non è passato"),
    ("controlli di qualità non superati", "il codice non ha passato i controlli di qualità"),
    ("manca il verde", "manca la prova che i controlli sono passati"),
    ("conflitto", "due lavori hanno cambiato le stesse righe"),
    ("test falliti", "alcune prove non sono passate"),
)
_PAROLE = (("controlli pubblici rossi", "alcuni controlli non sono passati"),
           ("controlli rossi", "alcuni controlli non sono passati"))
_SUPERFLUE = ("scrivi nel thread", "lo sistema claude", "tu non devi fare", "arriva in main con la promozione")


def _motivo(grezzo: str) -> str:
    basso = grezzo.lower()
    for cercato, semplice in _MOTIVI:
        if cercato in basso:
            return semplice
    return _corta(grezzo.lstrip(": ").removesuffix(": non pubblico") or "non è stato detto", 90)


def _land(testo: str) -> tuple[str, str] | None:
    if not testo.startswith("Land "):
        return None
    resto = testo[5:]
    if " NON pubblicato" in resto:
        tema, _, motivo = resto.partition(" NON pubblicato")
        return tre_righe(f"NON pubblicato: {_tema(tema)}", f"Perché: {_motivo(motivo)}", CLAUDE)
    tema, trovato, dopo = resto.partition(" pubblicato su ")
    if not trovato:
        return None
    ramo = dopo.partition(": ")[0]
    poi = "Entra in main da solo" if ramo == "sviluppo" else f"Ora è in {ramo}"
    return tre_righe(f"Pubblicato: {_tema(tema)}", poi)


def _promozione(testo: str) -> tuple[str, str] | None:
    pulito = testo.lstrip("✅❌ ").strip()
    if pulito.startswith("Promozione riuscita"):
        entrato = pulito.partition("Entra: ")[2].strip()
        cosa = "Pubblicato in main" + (f": {entrato}" if entrato else "")
        return tre_righe(cosa, "La promozione è finita", massimo=MAX_INTERA)
    if pulito.startswith("Promozione non fatta"):
        _, _, motivo = pulito.partition("com'è: ")
        if "in corso" in motivo.lower() or "non compare" in motivo.lower():  # solo attesa dei controlli: non è un fallimento
            return tre_righe("In attesa: promozione", "Perché: i controlli non sono ancora finiti",
                             "niente, riparte da sola")
        return tre_righe("NON pubblicato in main", f"Perché: {_motivo(motivo)}", "niente, riprova da sola ogni 10 minuti")
    return None


def _sviluppo(titolo: str, testo: str) -> tuple[str, str] | None:
    motivo = testo.partition(": ")[2]
    if titolo == "Sviluppo verde":
        return tre_righe("Riuscito: sviluppo è pronto per andare in main", "Controlli e Sonar sono a posto")
    if titolo == "Sviluppo non promuovibile":
        return tre_righe("NON pronto: sviluppo non può ancora andare in main", f"Perché: {_motivo(motivo)}",
                         "niente; se vuoi sapere di più chiedilo al coordinatore")
    return None


def _sonar(titolo: str, testo: str) -> tuple[str, str] | None:
    basso = titolo.lower()
    if "fermo per sonar" not in basso and "sonar blocca" not in basso:
        return None
    prima = "NON pubblicato in main: main fermo per Sonar"
    if not basso.endswith("da più di un'ora"):
        return tre_righe(prima, "Perché: il codice nuovo ha problemi da correggere prima", CLAUDE)
    fare = CLAUDE if "Lo sblocca l'ordine" in testo else "chiedi a Claude di correggere i problemi"
    return tre_righe(f"{prima} da più di un'ora", f"Perché: {_corta(testo, MAX_INTERA)}", fare)


_TITOLO_PUBBLICATO = re.compile(r"(Casa: )?(Pubblicato|\d+ pubblicazioni) in main")


def _pubblicazione_main(titolo: str, testo: str) -> tuple[str, str] | None:
    if not titolo.lower().endswith("in main"):
        return None
    if "In main ora c'è" in testo:
        cosa = testo.partition("In main ora c'è ")[2].partition(": ")[2]
    elif _TITOLO_PUBBLICATO.fullmatch(titolo):  # il testo è l'elenco dei lavori entrati: «per errore» non è un fallimento
        cosa = testo
    else:
        return None
    return tre_righe(f"Pubblicato in main: {_corta(cosa, MAX_INTERA)}", "La pubblicazione è finita", massimo=MAX_INTERA)


_SERVE = ("serve il tuo", "serve un tuo", "serve il sì", "serve il si", "attende il tuo", "in attesa del tuo", "permesso", "conferma")
_ROSSO = ("fallit", "non riuscit", "non fatta", "non pubblicat", "bocciat", "errore", "ci rossa", "test rossi", "bloccat", "interrott",
          "controlli rossi", "non è su ")


def _pulito(testo: str) -> str:
    """Via le frasi che non servono a chi legge («scrivi nel thread») e il gergo."""
    frasi = [f for f in testo.strip().split(". ") if not any(x in f.lower() for x in _SUPERFLUE)]
    frase = ". ".join(frasi).rstrip(". ")
    for gergo, semplice in _PAROLE:
        frase = frase.replace(gergo, semplice)
    return frase


def _generico(titolo: str, testo: str) -> tuple[str, str]:
    """Avviso non riconosciuto: l'esito si legge dalle parole chiave, il nome dal titolo o dall'inizio del testo."""
    basso = f"{titolo} {testo}".lower()
    cosa = titolo.removeprefix("Casa:").strip()
    inizio, due_punti, dopo = testo.strip().partition(": ")
    if due_punti and "-" in inizio and " " not in inizio:  # «nome-del-lavoro: com'è andata»
        cosa, testo = _tema(inizio), dopo
    frase = _pulito(testo)
    for prefisso in ("NON è ancora su sviluppo: ", "NON è su sviluppo: "):
        frase = frase.removeprefix(prefisso)
    frase = frase or cosa
    if any(p in basso for p in _SERVE):
        return tre_righe(f"Serve te: {cosa}", frase, "rispondi nel thread o nella chat del progetto")
    if "non è ancora su " in basso:  # solo coda dei controlli: né riuscito né fallito
        return tre_righe(f"In attesa: {cosa}", f"Perché: {frase}")
    if any(p in basso for p in _ROSSO):
        stato = "NON pubblicato" if "non è su " in basso or "non pubblicat" in basso else "NON riuscito"
        return tre_righe(f"{stato}: {cosa}", f"Perché: {frase}", CLAUDE)
    return tre_righe(f"Riuscito: {cosa}", frase)


def _vecchio(titolo: str, capo: str) -> tuple[str, str] | None:
    """Avviso col formato di prima («Esito: …», «Cosa devi fare tu: …»), mandato da codice non ancora aggiornato:
    si riscrive nel formato nuovo, così ne esce uno solo."""
    righe = [r.strip() for r in capo.split("\n") if r.strip()]
    esito = next((r.removeprefix("Esito:").strip() for r in righe if r.startswith("Esito:")), "")
    if not esito:
        return None
    fare = next((r.removeprefix("Cosa devi fare tu:").strip() for r in righe if r.startswith("Cosa devi fare tu:")), "")
    prima = [r for r in righe if not r.startswith(("Esito:", "Cosa devi fare tu:"))]
    cosa, causa = titolo.removeprefix("Casa:").strip(), " ".join(prima)
    if causa.startswith("Il lavoro «"):  # il titolo vecchio era finito dentro il testo
        cosa, causa = causa, ""
    if cosa.startswith("Il lavoro «"):
        cosa = cosa.removeprefix("Il lavoro «").partition("»")[0]
    basso = esito.lower()
    if basso.startswith("non "):
        stato = "NON pubblicato" if "pubblicat" in f"{titolo} {capo}".lower() else "NON riuscito"
    elif basso.startswith("in attesa"):
        stato = "In attesa"
    else:
        stato = "Pubblicato" if "pubblicat" in titolo.lower() else "Riuscito"
    motivo = esito.partition("Motivo: ")[2] or causa
    if stato.startswith(("NON", "In attesa")):
        perche = f"Perché: {_motivo(motivo or esito)}"
    else:
        perche = causa or "È andata a buon fine"
    if "thread" in fare.lower():
        fare = CLAUDE
    return tre_righe(f"{stato}: {cosa}", perche, fare or NIENTE)


def semplifica(titolo: str, testo: str) -> tuple[str, str]:
    """(riga 1, righe 2 e 3) per qualunque avviso; uno già semplice passa com'è."""
    if gia_semplice(testo):
        capo = _a_capo(testo)
        nuovo = _vecchio(titolo, capo)
        if nuovo:
            return nuovo
        if titolo.startswith(STATI):  # titolo e testo già separati: niente da rifare
            return titolo, capo
        prima, _, resto = capo.partition("\n")
        return prima, resto
    for trovato in (_sonar(titolo, testo), _land(testo), _promozione(testo), _sviluppo(titolo, testo),
                    _pubblicazione_main(titolo, testo)):
        if trovato:
            return trovato
    return _generico(titolo, testo)


_ICONE = (("NON ", "❌"), ("In attesa", "⏳"), ("Serve te", "🙋"))


def messaggio(icona: str, titolo: str, testo: str) -> str:
    """Il testo da mandare su Telegram: tre righe, l'icona davanti alla prima."""
    prima, resto = semplifica(titolo, testo)
    icona = next((i for inizio, i in _ICONE if prima.startswith(inizio)), icona)  # l'icona non contraddice mai le parole
    if prima.startswith(("Pubblicato", "Riuscito")) and icona in ("❌", "⛔", "🔴"):
        icona = "✅"
    return f"{icona} {prima}\n{resto}".strip()


def e_di_prova(titolo: str) -> bool:
    """Avvisi di prova (fatti a mano o dai test): non devono arrivare a Titolare."""
    t = " ".join(titolo.lower().split())
    for inizio in ("casa:", "non riuscito:", "non pubblicato:", "riuscito:", "pubblicato:", "in attesa:", "serve te:"):
        t = t.removeprefix(inizio).strip()
    return t == "prova" or t.startswith("prova ") or t in ("titolo", "t", "b", "x")


_NOMI = {
    "sviluppo verde": ("controllo di sviluppo riuscito", "controlli di sviluppo riusciti"),
    "sviluppo non promuovibile": ("controllo di sviluppo non ancora a posto", "controlli di sviluppo non ancora a posto"),
    "software house": ("avviso della casa", "avvisi della casa"),
    "ai-software-house": ("avviso della casa", "avvisi della casa"),
    "copertura sonar": ("giro di copertura Sonar", "giri di copertura Sonar"),
}


def _nome(titolo: str, quanti: int) -> str:
    chiave = " ".join(titolo.lower().split()).removeprefix("casa:").strip()
    if chiave in _NOMI:
        return _NOMI[chiave][quanti != 1]
    return chiave if quanti == 1 else f"{chiave} (più volte)"


def riepilogo(conteggi: dict[str, int]) -> str:
    """Una frase: cosa è successo nell'ultima ora. Gli avvisi che chiedono te arrivano subito, qui c'è solo routine."""
    voci = [(n, c) for n, c in sorted(conteggi.items(), key=lambda x: -x[1]) if c > 0 and not n.startswith("(")]
    if not voci:
        return "🕐 Nell'ultima ora: niente di nuovo. Nessuna azione richiesta."
    pezzi = [f"{c} {_nome(n, c)}" for n, c in voci[:4]]
    if len(voci) > 4:
        pezzi.append(f"altri {sum(c for _, c in voci[4:])}")
    return f"🕐 Nell'ultima ora: {', '.join(pezzi)}. Nessuna azione richiesta."
