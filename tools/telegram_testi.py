"""Testi semplici per Mac e Telegram: ogni avviso in tre righe, il riepilogo orario in una frase.

Schema fisso, pensato per chi non è tecnico:
  riga 1: cosa è successo, in italiano normale
  riga 2: «Esito: riuscito» oppure «Esito: NON riuscito» (commit abbreviato solo qui, in fondo)
  riga 3: «Cosa devi fare tu: niente» oppure l'azione precisa

Solo libreria standard: lo carica anche lo script ~/.house-notify/telegram_notifica.py (fuori dal repo) con il percorso
del file, quindi niente import di altri moduli della casa. Chi non riconosce un avviso lo lascia com'è nella riga 1.
"""
from __future__ import annotations

NIENTE = "Cosa devi fare tu: niente"
FARE = "Cosa devi fare tu:"
MAX_RIGA = 140
MAX_INTERA = 1500  # promozione: l'elenco di cosa è entrato va detto tutto
_MARCA = "\nCosa devi fare tu:"


def _corta(testo: str, massimo: int = MAX_RIGA) -> str:
    testo = " ".join(testo.split())
    return testo if len(testo) <= massimo else testo[: massimo - 1].rstrip(" ,;:") + "…"


def _tema(nome: str) -> str:
    return nome.replace("-", " ").replace("_", " ").strip()


def _a_capo(testo: str) -> str:
    """Il testo può arrivare con «\\n» scritto in lettere (passa da uno script di notifica): lo riporto a capo vero."""
    return testo.replace("\\n", "\n")


def gia_semplice(testo: str) -> bool:
    return _MARCA in _a_capo(testo)


def tre_righe(cosa: str, esito: str, fare: str = NIENTE, commit: str = "", massimo: int = MAX_RIGA) -> tuple[str, str]:
    """(riga 1, righe 2 e 3). Il commit, se c'è, sta solo in fondo alla riga dell'esito."""
    riga_esito = f"Esito: {esito}" + (f" (commit {commit[:8]})" if commit else "")
    riga_fare = fare if fare.startswith(FARE) else f"{FARE} {fare}"
    return _corta(cosa, massimo), f"{riga_esito}\n{riga_fare}"


def _land(testo: str) -> tuple[str, str] | None:
    if not testo.startswith("Land "):
        return None
    resto = testo[5:]
    if " NON pubblicato" in resto:
        tema, _, motivo = resto.partition(" NON pubblicato")
        return tre_righe(f"Il lavoro «{_tema(tema)}» NON è stato pubblicato",
                         f"NON riuscito. Motivo: {_corta(motivo.lstrip(': '), 90)}",
                         "niente, se ne occupa il thread che ha lanciato la pubblicazione")
    tema, trovato, dopo = resto.partition(" pubblicato su ")
    if not trovato:
        return None
    ramo, _, commit = dopo.partition(": ")
    return tre_righe(f"Il lavoro «{_tema(tema)}» è stato pubblicato su {ramo}", "riuscito", commit=commit.strip())


def _commit_in(frase: str) -> str:
    for parola in frase.replace(".", " ").replace(",", " ").split():
        if len(parola) >= 7 and all(c in "0123456789abcdef" for c in parola):
            return parola
    return ""


def _promozione(testo: str) -> tuple[str, str] | None:
    pulito = testo.lstrip("✅❌ ").strip()
    if pulito.startswith("Promozione riuscita"):
        _, _, entrato = pulito.partition("Entra: ")
        cosa = "Promozione in main fatta" + (f": entra {entrato.strip()}" if entrato else "")
        return tre_righe(cosa, "riuscito", commit=_commit_in(pulito.partition("Entra: ")[0]), massimo=MAX_INTERA)
    if pulito.startswith("Promozione non fatta"):
        _, _, motivo = pulito.partition("com'è: ")
        if "in corso" in motivo.lower() or "non compare" in motivo.lower():  # solo attesa dei controlli: non è un fallimento
            return tre_righe("La promozione in main aspetta i controlli sulla copia pubblica", "in attesa, main resta com'è",
                             "niente, riparte da sola appena i controlli finiscono")
        return tre_righe("La promozione in main NON è stata fatta",
                         f"NON riuscito, main resta com'è. Motivo: {_corta(motivo, 90)}",
                         "niente, il giro automatico riprova da solo ogni 10 minuti")
    return None


def _sviluppo(titolo: str, testo: str) -> tuple[str, str] | None:
    sha, _, motivo = testo.partition(": ")
    if titolo == "Sviluppo verde":
        return tre_righe("Sviluppo è pronto per andare in main", "riuscito (controlli e Sonar a posto)", commit=sha)
    if titolo == "Sviluppo non promuovibile":
        return tre_righe("Sviluppo non può ancora andare in main", f"NON pronto. Motivo: {_corta(motivo, 90)}",
                         "niente subito; se vuoi sapere di più chiedilo nel thread del coordinatore", commit=sha)
    return None


def _sonar(titolo: str) -> tuple[str, str] | None:
    if "sonar blocca" not in titolo.lower():
        return None
    return tre_righe("Sonar ha trovato problemi nuovi: la promozione è ferma", "NON riuscito, serve una correzione",
                     "niente, i dettagli sono in runs/sonar-segnalazioni-*.txt e si correggono dal thread di sviluppo")


def _pubblicazione_main(titolo: str, testo: str) -> tuple[str, str] | None:
    if not titolo.lower().endswith("in main") or "In main ora c'è" not in testo:
        return None
    resto = testo.partition("In main ora c'è ")[2]
    commit, _, cosa = resto.partition(": ")
    return tre_righe(f"Pubblicato in main: {_corta(cosa, MAX_INTERA)}", "riuscito", commit=commit.strip(), massimo=MAX_INTERA)


_SERVE = ("serve il tuo", "serve un tuo", "serve il sì", "serve il si", "attende il tuo", "in attesa del tuo", "permesso", "conferma")
_ROSSO = ("fallit", "non riuscit", "non fatta", "non pubblicat", "bocciat", "errore", "ci rossa", "test rossi", "bloccat", "interrott",
          "controlli rossi", "non è su ")


def _generico(titolo: str, testo: str) -> tuple[str, str]:
    """Avviso non riconosciuto: il testo resta com'è (accorciato), l'esito si legge dalle parole chiave."""
    base = testo.strip() or titolo
    basso = f"{titolo} {testo}".lower()
    if any(p in basso for p in _SERVE):
        return tre_righe(base, "in attesa di te", "rispondi nel thread o nella chat del progetto")
    if "non è ancora su " in basso:  # solo coda dei controlli: né riuscito né fallito
        return tre_righe(base, "in attesa")
    if any(p in basso for p in _ROSSO):
        return tre_righe(base, "NON riuscito", "niente subito, lo sistema il thread che se ne occupa")
    return tre_righe(base, "riuscito")


def semplifica(titolo: str, testo: str) -> tuple[str, str]:
    """(riga 1, righe 2 e 3) per qualunque avviso; uno già semplice passa com'è."""
    if gia_semplice(testo):
        capo = _a_capo(testo)
        if capo.startswith("Esito:"):  # titolo e testo già separati (notifica del Mac): niente da rifare
            return titolo, capo
        prima, _, resto = capo.partition("\n")
        return prima, resto
    for trovato in (_land(testo), _promozione(testo), _sviluppo(titolo, testo), _sonar(titolo),
                    _pubblicazione_main(titolo, testo)):
        if trovato:
            return trovato
    return _generico(titolo, testo)


def messaggio(icona: str, titolo: str, testo: str) -> str:
    """Il testo da mandare su Telegram: tre righe, l'icona davanti alla prima."""
    prima, resto = semplifica(titolo, testo)
    return f"{icona} {prima}\n{resto}".strip()


def e_di_prova(titolo: str) -> bool:
    """Avvisi di prova (fatti a mano o dai test): non devono arrivare a Titolare."""
    t = " ".join(titolo.lower().split()).removeprefix("casa:").strip()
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
