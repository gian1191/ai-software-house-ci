"""Modulo per decidere se un ordine va eseguito in base allo storico."""

from datetime import datetime
from typing import List, Optional

from tools import fila_scadenze

SERVIZI_NON_PRONTI = "Servizi non pronti"  # la casa non è nemmeno partita: l'ordine non c'entra
NON_PARTITO = "⏸️ non partito"  # mancava qualcosa sul ramo di lavoro: nessun tentativo consumato
RECUPERO = "RECUPERO non partito"  # gli avvii precedenti si erano fermati sul controllo: si riparte da zero


def _senza_provare(riga_finito: str) -> bool:
    """Vero se la riga «finito» è un «Servizi non pronti», di qualunque data: l'ordine non è mai stato provato.

    Prima i «non pronti» fino al 23/11 restavano contati: ordini mai provati finivano senza più tentativi,
    senza essere bocciati (quindi nemmeno spezzati) e la fila restava ferma."""
    return " finito " in riga_finito and (SERVIZI_NON_PRONTI in riga_finito or NON_PARTITO in riga_finito)


def tentativi_veri(righe_ordine: List[str]) -> int:
    """Avvii dell'ordine che hanno davvero provato: quelli finiti con «Servizi non pronti» non contano."""
    conteggio = 0
    for numero, riga in enumerate(righe_ordine):
        if RECUPERO in riga:
            conteggio = 0
        if " avviato " not in riga:
            continue
        seguente = righe_ordine[numero + 1] if numero + 1 < len(righe_ordine) else ""
        if _senza_provare(seguente):
            continue
        conteggio += 1
    return conteggio


def _pausa_finita(riga_saltato: str, adesso: Optional[datetime]) -> bool:
    """Vero se la riga «SALTATO» è senza data (vecchio formato) o più vecchia della pausa."""
    if fila_scadenze.data_della_riga(riga_saltato, " SALTATO ") is None:
        return True
    return fila_scadenze.scaduta(riga_saltato, fila_scadenze.PAUSA_SALTATO, adesso, " SALTATO ")


def da_eseguire(nome: str, righe_stato: List[str], max_tentativi: int = 3, adesso: Optional[datetime] = None) -> bool:
    """
    Decide se un ordine va eseguito.

    Args:
        nome: Nome dell'ordine (es. "rilavora-pr-30")
        righe_stato: Righe del file fila-stato.txt nel formato:
            "<nome>: avviato <data>"
            "<nome>: finito <data> <esito>"
        max_tentativi: Massimo numero di tentativi permessi (default 3)

    Returns:
        True se l'ordine va eseguito, False altrimenti.

    Regole:
        1. Nessuna riga che inizia con "<nome>:" -> True (mai eseguito)
        2. Ultima riga del nome è "avviato" (in corso) -> False
        3. Ultima riga è "finito" con "✅" -> False
        4. Ultima riga è "finito" con "⚠️" o "❌" o senza esito: True solo se le righe
           "avviato" di quel nome (senza quelli finiti con «Servizi non pronti») sono meno di max_tentativi, altrimenti False
        5. Ultima riga è «SALTATO ... freno serie»: l'ordine non è mai stato provato -> True, ma solo dopo
           la pausa (fila_scadenze.PAUSA_SALTATO): prima la fila passa agli ordini dopo, invece di riprendere sempre lo stesso
    """
    # Filtra le righe che appartengono a questo ordine (confronto esatto del prefisso)
    prefisso = nome + ":"
    righe_ordine = [r for r in righe_stato if r.startswith(prefisso)]

    # Regola 1: mai eseguito
    if not righe_ordine:
        return True

    # Trova l'ultima riga per questo ordine
    ultima_riga = righe_ordine[-1]

    # Regola 2: in corso (ultima riga è "avviato")
    if " avviato " in ultima_riga:
        return False

    # Regola 3: finito con ✅
    if " finito " in ultima_riga and "✅" in ultima_riga:
        return False

    # Regola 4: finito con ⚠️ o ❌, oppure senza nessun esito (sessione interrotta: la fila non trova
    # la riga di verdetto e scrive «finito <data>» e basta): vale come non approvato.
    if " finito " in ultima_riga and ("✅" not in ultima_riga):
        # Conta quante volte è stato avviato questo ordine
        return tentativi_veri(righe_ordine) < max_tentativi

    # Regola 5: saltato dal «freno serie», quindi mai provato: va rimesso in coda.
    if " SALTATO " in ultima_riga and "freno serie" in ultima_riga:
        return _pausa_finita(ultima_riga, adesso)

    # Default: non eseguire (stato sconosciuto)
    return False
