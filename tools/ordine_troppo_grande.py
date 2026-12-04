"""Regola per decidere se un ordine è troppo grande per i modelli gratuiti."""

MAX_FILE = 3
MAX_CICLI_PRECEDENTI = 7


def file_citati(testo_ordine: str) -> set[str]:
    """
    Trova nel testo le righe che contengono 'FILE:' e restituisce l'insieme dei percorsi.

    Accetta sia "FILE: percorso" che "FILE:percorso" (con o senza spazio dopo i due punti).

    Args:
        testo_ordine: Testo dell'ordine da analizzare.

    Returns:
        Set di percorsi file citati nell'ordine.
    """
    percorsi = set()
    for riga in testo_ordine.splitlines():
        riga_stripped = riga.strip()
        if riga_stripped.startswith("FILE:"):
            # Rimuove "FILE:" e spazi iniziali
            percorso = riga_stripped[5:].lstrip()
            if percorso:
                percorsi.add(percorso)
    return percorsi


def troppo_grande(testo_ordine: str, cicli_precedenti: int = 0) -> bool:
    """
    Determina se un ordine è troppo grande per i modelli gratuiti.

    Un ordine è troppo grande se:
    - cita più di MAX_FILE file, oppure
    - ha cicli_precedenti >= MAX_CICLI_PRECEDENTI.

    Args:
        testo_ordine: Testo dell'ordine da analizzare.
        cicli_precedenti: Numero di cicli di lavoro già eseguiti (default 0).

    Returns:
        True se l'ordine è troppo grande, False altrimenti.
    """
    num_file = len(file_citati(testo_ordine))
    return num_file > MAX_FILE or cicli_precedenti >= MAX_CICLI_PRECEDENTI
