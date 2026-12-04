"""Stesso errore, ciclo dopo ciclo: la casa lo riconosce per «famiglia» e smette di sprecare cicli.

Sessioni 021555, 092646, 095541, 102711, 142447 del 25/11: 7-14 cicli ciascuna, quasi sempre lo stesso
difetto di fila («nessun blocco applicato», nome definito due volte, modulo chiamato test_…).
Qui si fa tutto senza modelli: riconoscere la famiglia del difetto dal testo dei controlli, dare al Developer
l'istruzione giusta al secondo ciclo uguale, fermare la sessione (spiegando la causa) al quarto.
"""
from __future__ import annotations

NESSUNA_MODIFICA = "nessuna_modifica"
DOPPIONI = "definito_piu_volte"
MODULO_TEST = "modulo_scambiato_per_test"
NOME_INESISTENTE = "nome_inesistente"
TIPI_LINT = "mypy_ruff"
ALTRO = "altro"

# Ordine che conta: la prima frase che compare decide.
_FRASI = [
    (NESSUNA_MODIFICA, ("non cambiano nessun file", "non ha cambiato nessun file", "nessun blocco applicato",
                        "nessuna modifica al codice", "modifiche non sono state applicate")),
    (DOPPIONI, ("è definito più volte",)),
    (MODULO_TEST, ("non contiene nessuna funzione test",)),
    (NOME_INESISTENTE, ("non esiste in ",)),
    (TIPI_LINT, ("type check", "lint ", "mypy", "ruff")),
]

# Famiglie che non migliorano da sole: se tornano uguali la sessione va fermata. Mypy, ruff e test
# falliti no: possono scendere un errore alla volta.
FERMABILI = {NESSUNA_MODIFICA, DOPPIONI, MODULO_TEST, NOME_INESISTENTE}
SOGLIA_AZIONE = 2   # alla seconda volta di fila il Developer riceve l'istruzione mirata
SOGLIA_STOP = 4     # alla quarta di fila la sessione si ferma e dice perché

_ISTRUZIONI = {
    NESSUNA_MODIFICA: (
        "I tuoi blocchi non si applicano. Cambia metodo: scrivi la funzione nuova in un FILE NUOVO "
        "(un solo blocco FILE / SEARCH vuoto / REPLACE, tutto il testo del file) e nel file esistente fai UNA SOLA "
        "modifica minima: una riga di collegamento (import o chiamata), con SEARCH di una sola riga copiata uguale."),
    DOPPIONI: (
        "Nel file lo stesso nome è definito più volte: hai accodato invece di sostituire. Riscrivi il file PER INTERO, "
        "una sola volta, con un solo blocco FILE / SEARCH vuoto / REPLACE, ogni funzione e classe una sola volta."),
    MODULO_TEST: (
        "Un modulo il cui nome inizia con test_ viene scambiato per un test. Dai al modulo un nome che non inizi con "
        "test_ (per esempio tools/ombra_prove.py), aggiorna gli import, e lascia i test in tests/test_….py."),
    NOME_INESISTENTE: (
        "Il test o il codice usa un nome che nel modulo non esiste. Apri il modulo, copia i nomi ESATTI delle sue "
        "funzioni e usa solo quelli: non inventarne altri."),
}

_CAUSE = {
    NESSUNA_MODIFICA: "i blocchi di modifica non si applicano al file esistente (ordine da spezzare: file nuovo + una riga di collegamento)",
    DOPPIONI: "il file ha le stesse funzioni definite più volte (riscrittura accodata)",
    MODULO_TEST: "un modulo chiamato test_… viene scambiato per un test (va rinominato)",
    NOME_INESISTENTE: "test e codice usano nomi diversi per la stessa funzione",
}


def famiglia(feedback: str) -> str:
    """La famiglia del difetto descritto dal feedback dei controlli («altro» se non si riconosce)."""
    testo = (feedback or "").lower()
    for nome, frasi in _FRASI:
        if any(f in testo for f in frasi):
            return nome
    return ALTRO


def _senza_altro_in_mezzo(storico: list[str]) -> list[str]:
    """Lo storico senza i cicli «altro» (test falliti, QA) in mezzo: non interrompono una serie di difetti uguali.

    Sessione 141011: «nessuna modifica» ai cicli 2-6 e 8, con un ciclo «altro» in mezzo che azzerava il conteggio.
    Se l'ultimo ciclo è «altro» resta: vuol dire che il difetto è cambiato e la serie è finita.
    """
    if not storico:
        return []
    return [f for f in storico[:-1] if f != ALTRO] + [storico[-1]]


def di_fila(storico: list[str], nome: str | None = None) -> int:
    """Quante volte di fila (in fondo allo storico) compare la stessa famiglia; 0 se `nome` non è l'ultima.

    I cicli «altro» in mezzo non interrompono la serie."""
    storico = _senza_altro_in_mezzo(storico)
    if not storico or (nome is not None and storico[-1] != nome):
        return 0
    ultima = storico[-1]
    n = 0
    for f in reversed(storico):
        if f != ultima:
            break
        n += 1
    return n


def ripetuta(storico: list[str], volte: int = SOGLIA_AZIONE) -> str | None:
    """La famiglia (con istruzione mirata) che torna `volte` cicli di fila, altrimenti None."""
    if storico and storico[-1] in _ISTRUZIONI and di_fila(storico) >= volte:
        return storico[-1]
    return None


def da_fermare(storico: list[str]) -> bool:
    """True se una famiglia che non migliora da sola è tornata SOGLIA_STOP cicli di fila."""
    return bool(storico) and storico[-1] in FERMABILI and di_fila(storico) >= SOGLIA_STOP


def istruzione(nome: str) -> str:
    return _ISTRUZIONI.get(nome, "")


def causa(nome: str) -> str:
    return _CAUSE.get(nome, "lo stesso difetto si è ripetuto ciclo dopo ciclo")


def aggiorna(storico: list | None, feedback: str, tenute: int = 12) -> list[str]:
    """Storico con la famiglia di questo feedback in fondo (ne tiene le ultime `tenute`)."""
    return [*(storico or []), famiglia(feedback)][-tenute:]
