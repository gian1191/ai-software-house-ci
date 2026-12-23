"""Il confronto fra due tempi, al posto di un limite stretto in secondi (ordine S18).

Un limite in secondi dipende da quanto è veloce o occupato il computer: sul Mac che lavora ad altro una prova diventa
rossa senza che niente sia rotto. Qui lo stesso lavoro si fa in due modi, uno subito dopo l'altro: dieci testi lunghi un
decimo e un testo intero. Chi è sano ci mette più o meno lo stesso tempo; chi esplode sui testi lunghi, molte volte tanto.
"""
import math
import time

VOLTE_IN_PIU = 6  # quante volte può costare il testo intero rispetto ai dieci pezzi
TETTO = 25  # secondi di processore: solo per un blocco vero
GIRI = 3  # vale il tempo migliore, e appena basta ci si ferma
MINIMO = 0.05  # secondi: sotto, i dieci pezzi sono troppo veloci per misurarci sopra un rapporto


def _spesi(lavoro, testo, volte, prima):
    """Il tempo di processore di `volte` letture di `testo`. `prima` toglie i ricordi e non si conta."""
    spesi = 0
    for _ in range(volte):
        if prima:
            prima()
        inizio = time.process_time()
        lavoro(testo)
        spesi += time.process_time() - inizio
    return spesi


def controlla_il_tempo(prova, lavoro, costruisci, misure, prima=None):
    """Rossa se `lavoro` cresce troppo col testo. `costruisci(n)` fa un testo di `n` pezzi.

    `misure` sono i numeri di pezzi da provare, dal più piccolo: un guardiano rotto si ferma sul testo corto, perché su
    quello intero potrebbe non finire più.
    """
    for quanti in misure:
        piccolo, grande = costruisci(quanti // 10), costruisci(quanti)
        a_pezzi = intero = math.inf
        for _ in range(GIRI):
            a_pezzi = min(a_pezzi, _spesi(lavoro, piccolo, 10, prima))
            intero = min(intero, _spesi(lavoro, grande, 1, prima))
            soglia = max(a_pezzi, MINIMO) * VOLTE_IN_PIU
            if intero < soglia:
                break
        misura = f"{quanti} pezzi: tutto insieme {intero:.3f} secondi, dieci testi da un decimo {a_pezzi:.3f}"
        prova.assertLess(intero, soglia, misura)
        prova.assertLess(intero, TETTO, misura)
