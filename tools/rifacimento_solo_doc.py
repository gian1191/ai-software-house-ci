"""Quando a un lavoro buono manca solo la documentazione, si fanno scrivere solo le pagine che mancano.

Invece di rimettere in fila tutto il lavoro come «rilavora-pr-N», nasce un ordine piccolo «documenta-pr-N»
che crea, sul ramo della PR, le pagine che doc_obbligatoria chiede: docs/guida/pr-<N>-novita.md e,
se manca la parte tecnica, docs/architettura/pr-<N>-novita.md. Lo mette in fila tools/rilavora_senza_esito.py.
    solo_documentazione("manca la documentazione")  -> True
    solo_documentazione("test rossi")               -> False
    ordine_doc(779, ["tools/x.py"])                 -> testo dell'ordine
"""
from __future__ import annotations

import re

from tools import doc_obbligatoria, handover_documentazione

def _pulito(testo: str) -> str:
    """Minuscole e spazi singoli: le frasi si confrontano senza badare a maiuscole e spazi."""
    return " ".join(testo.split()).lower()


# Le sole frasi che dicono «manca la documentazione». Qualunque altra parola nel motivo dà falso (ordine C21).
FRASI_NOTE = (
    # le frasi intere di doc_obbligatoria.manca_documentazione (manca tutto / manca la guida / manca la tecnica):
    # le scrive il controllo di session_sync.sh land e degli hook, e cominciano con
    # «Il codice è cambiato ma manca la documentazione»
    *(doc_obbligatoria.manca_documentazione(cambiati)[0]
      for cambiati in (["x.py"], ["x.py", "docs/architettura/x.md"], ["x.py", "docs/guida/x.md"])),
    "manca la documentazione tecnica",  # forma breve della prima pagina che doc_obbligatoria chiede
    "manca la documentazione",  # come la casa riassume il blocco (docs/guida/hook-doc-messaggi.md)
    "documentazione mancante",  # titolo del blocco nella guida (docs/guida/02-come-si-usa.md)
    "manca la guida",  # forma breve della seconda pagina che doc_obbligatoria chiede
)
# le più lunghe per prime, così «manca la documentazione tecnica» non viene letta come «manca la documentazione»
_FRASI = sorted({_pulito(f) for f in FRASI_NOTE}, key=len, reverse=True)
# quello che può restare tra una frase nota e l'altra: segni di punteggiatura, «e», «ed», spazi
_COLLANTE = re.compile(r"(?:[\s.,;:!+]|\be\b|\bed\b)*")


def solo_documentazione(motivo: str) -> bool:
    """Vero solo se il motivo è fatto soltanto di frasi note di FRASI_NOTE; tutto il resto è falso."""
    if not isinstance(motivo, str):
        return False
    resto, trovate = _pulito(motivo), 0
    for frase in _FRASI:
        trovate += resto.count(frase)
        resto = resto.replace(frase, ";")
    return trovate > 0 and _COLLANTE.fullmatch(resto) is not None


def nome_ordine(numero_pr: int) -> str:
    return f"documenta-pr-{int(numero_pr)}.txt"


def pagine_mancanti(numero_pr: int, file_cambiati: list[str]) -> list[str]:
    """Le pagine da scrivere, come le chiede doc_obbligatoria; tutte e due se non si sa cosa manca.

    Una pagina in più non fa danni, una sbagliata lascia la PR ferma."""
    mancano = doc_obbligatoria.manca_documentazione(file_cambiati)
    return [percorso.format(numero=int(numero_pr)) for nome, percorso, _ in handover_documentazione.DOCUMENTI
            if not mancano or any(nome in frase for frase in mancano)]


def ordine_doc(numero_pr: int, file_cambiati: list[str]) -> str:
    """Testo di un ordine che crea solo le pagine di documentazione che mancano, sul ramo della PR."""
    numero = int(numero_pr)
    file_cambiati = list(file_cambiati)
    pagine = pagine_mancanti(numero, file_cambiati)
    spiegazioni = {percorso.format(numero=numero): f"{nome}: {contenuto}"
                   for nome, percorso, contenuto in handover_documentazione.DOCUMENTI}
    da_scrivere = "\n".join(f"- {p} ({spiegazioni[p]})" for p in pagine)
    elenco_pagine = ("esiste " if len(pagine) == 1 else "esistono ") + " e ".join(pagine)
    codice = [f for f in file_cambiati if doc_obbligatoria.e_codice(f)]
    elenco = "\n".join(f"- {f}" for f in codice) or "- (nessun file di codice)"
    return (
        f"SCOPO: la PR {numero} entra in sviluppo con la sua documentazione.\n"
        "AGENTE: costruttore\n"
        f"SPIEGAZIONE SEMPLICE: La PR {numero} è rimasta bloccata solo perché manca la documentazione. "
        "Il lavoro è buono: scrivi solo le pagine che mancano, senza rifare il resto.\n"
        f"QUANDO È FATTO, LO VEDI COSÌ: {elenco_pagine.capitalize()} e la PR non è più bloccata per la documentazione.\n"
        f"PARTE TECNICA: lavora sul ramo della PR {numero}.\n"
        f"File di codice cambiati dalla PR (solo da leggere, non toccarli):\n{elenco}\n"
        f"Crea solo questi file nuovi (blocco FILE con SEARCH vuoto):\n{da_scrivere}\n"
        f"Criterio di accettazione: {elenco_pagine} e nient'altro è cambiato.\n"
        "Non modificare altri file.\n"
    )
