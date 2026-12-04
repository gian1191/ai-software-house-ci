"""Modulo per calcolare la percentuale di righe duplicate in un testo."""


def percentuale_duplicata(testo: str, minimo_righe: int = 3) -> float:
    """
    Calcola la percentuale di righe duplicate nel testo.

    Considera solo righe non vuote (dopo strip). Una riga è duplicata se fa parte
    di una sequenza di almeno `minimo_righe` righe consecutive che è già comparsa
    prima nel testo.

    Args:
        testo: Il testo da analizzare.
        minimo_righe: Lunghezza minima della sequenza consecutiva per considerarla
            duplicata (default 3).

    Returns:
        Percentuale di righe duplicate (0.0 - 100.0). Testo vuoto -> 0.0.
    """
    # Estrae righe non vuote dopo strip
    righe = [riga.strip() for riga in testo.splitlines() if riga.strip()]

    if not righe:
        return 0.0

    totale_righe = len(righe)
    righe_duplicate = set()  # Indici delle righe che sono duplicate

    # Per ogni posizione di partenza, cerca la sequenza più lunga che si ripete
    for i in range(totale_righe):
        # La massima lunghezza possibile da questa posizione
        max_len = totale_righe - i
        if max_len < minimo_righe:
            break

        # Trova la più lunga sequenza che inizia in i e appare prima
        max_lunghezza_trovata = 0
        for lunghezza in range(minimo_righe, max_len + 1):
            sequenza = tuple(righe[i:i + lunghezza])

            # Controlla se la stessa sequenza appare in una posizione precedente
            trovata_prima = False
            for j in range(0, i):
                if j + lunghezza <= totale_righe:
                    if tuple(righe[j:j + lunghezza]) == sequenza:
                        trovata_prima = True
                        break

            if trovata_prima:
                max_lunghezza_trovata = lunghezza
            else:
                # Se una sequenza di questa lunghezza non si trova prima,
                # quelle più lunghe non si troveranno neanche (condividono il prefisso)
                break

        # Marca tutte le righe della sequenza più lunga trovata come duplicate
        if max_lunghezza_trovata >= minimo_righe:
            for k in range(i, i + max_lunghezza_trovata):
                righe_duplicate.add(k)

    return (len(righe_duplicate) / totale_righe) * 100.0


def sopra_soglia(testo: str, soglia: float = 3.0) -> bool:
    """
    Verifica se la percentuale di righe duplicate supera la soglia.

    Args:
        testo: Il testo da analizzare.
        soglia: Soglia percentuale (default 3.0).

    Returns:
        True se la percentuale è maggiore della soglia.
    """
    return percentuale_duplicata(testo) > soglia
