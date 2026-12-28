"""Il confronto fra due tempi, al posto di un limite stretto in secondi (ordini S18 e S34).

Un limite in secondi dipende da quanto è veloce o occupato il computer: sul Mac che lavora ad altro una prova diventa
rossa senza che niente sia rotto. Qui lo stesso lavoro si fa in due modi, uno subito dopo l'altro: dieci testi lunghi un
decimo e un testo intero. Chi è sano ci mette più o meno lo stesso tempo; chi esplode sui testi lunghi, molte volte tanto.

S34: il Mac ha nuclei veloci e nuclei lenti, e quando è occupato sposta il lavoro dagli uni agli altri: anche il tempo di
processore dello stesso lavoro cambia di tre o quattro volte, e il confronto viene storto (rosso con un guardiano sano, o
verde con uno lento). Perciò durante la misura batte un metro: un lavoretto sempre uguale, rifatto ogni pochi centesimi di
secondo. Ogni tratto di lavoro si conta in battute del metro preso lì accanto, non in secondi.
"""
import math
import re
import signal
import time

VOLTE_IN_PIU = 6  # quante volte può costare il testo intero rispetto ai dieci pezzi
TETTO = 25  # secondi di processore: solo per un blocco vero
GIRI = 3  # vale il tempo migliore, e appena basta ci si ferma
MINIMO = 0.05  # secondi: sotto, i dieci pezzi sono troppo veloci per misurarci sopra un rapporto
OGNI = 0.02  # secondi di processore fra una battuta del metro e l'altra
_PAROLA_DEL_METRO = re.compile(r"[a-z]+\d")


def _metro():
    """Il tempo di un lavoretto sempre uguale (circa un millesimo di secondo), fatto come lavorano i guardiani: lettere,
    parole, elenchi. Dice a che passo va la macchina in questo momento."""
    inizio = time.thread_time()
    for giro in range(300):
        parole = [_PAROLA_DEL_METRO.sub("x", parola).lower() for parola in f"git{giro} push a{giro} 'main' $X".split()]
        "".join(c for c in " ".join(parole) if c != "'")
    return time.thread_time() - inizio


class _Battute:
    """Quante volte il metro sta nel lavoro fatto. Il lavoro si taglia a tratti: ogni tratto si divide per il metro preso
    prima e dopo, così un cambio di passo a metà non sposta il conto."""

    def __init__(self):
        self.battute, self.passo = 0, math.inf  # il passo è il metro più veloce visto

    def __enter__(self):
        self._metro = _metro()
        self._vecchio = signal.signal(signal.SIGPROF, self._suona)
        self._da = time.thread_time()
        signal.setitimer(signal.ITIMER_PROF, OGNI)
        return self

    def _suona(self, *_):
        self._batti()
        signal.setitimer(signal.ITIMER_PROF, OGNI)  # una battuta alla volta: mai una dentro l'altra, anche se il metro è lento

    def _batti(self):
        tratto = time.thread_time() - self._da
        dopo = _metro()
        self.battute += tratto / ((self._metro + dopo) / 2)
        self.passo = min(self.passo, self._metro, dopo)
        self._metro, self._da = dopo, time.thread_time()

    def __exit__(self, *_):
        signal.setitimer(signal.ITIMER_PROF, 0)
        # mai tornare alla risposta di serie: un ultimo segnale in ritardo spegnerebbe le prove
        signal.signal(signal.SIGPROF, signal.SIG_IGN if self._vecchio in (None, signal.SIG_DFL) else self._vecchio)
        self._batti()


def _spesi(lavoro, testo, volte, prima):
    """Le battute del metro in `volte` letture di `testo`, e il metro più veloce. `prima` toglie i ricordi e non si conta."""
    battute, passo = 0, math.inf
    for _ in range(volte):
        if prima:
            prima()
        with _Battute() as conto:
            lavoro(testo)
        battute, passo = battute + conto.battute, min(passo, conto.passo)
    return battute, passo


def controlla_il_tempo(prova, lavoro, costruisci, misure, prima=None):
    """Rossa se `lavoro` cresce troppo col testo. `costruisci(n)` fa un testo di `n` pezzi.

    `misure` sono i numeri di pezzi da provare, dal più piccolo: un guardiano rotto si ferma sul testo corto, perché su
    quello intero potrebbe non finire più.
    """
    for quanti in misure:
        piccolo, grande = costruisci(quanti // 10), costruisci(quanti)
        pezzi = tutto = passo = math.inf
        for _ in range(GIRI):
            nuovi, passo_pezzi = _spesi(lavoro, piccolo, 10, prima)
            nuovo, passo_tutto = _spesi(lavoro, grande, 1, prima)
            pezzi, tutto, passo = min(pezzi, nuovi), min(tutto, nuovo), min(passo, passo_pezzi, passo_tutto)
            a_pezzi, intero = pezzi * passo, tutto * passo  # di nuovo in secondi, al passo più veloce visto
            base = max(a_pezzi, MINIMO)
            if intero < base * VOLTE_IN_PIU:
                break
        misura = (f"{quanti} pezzi: tutto insieme {intero:.3f} secondi, dieci testi da un decimo {a_pezzi:.3f}: "
                  f"{intero / base:.1f} volte tanto, il massimo è {VOLTE_IN_PIU}")
        prova.assertLess(intero, base * VOLTE_IN_PIU, misura)
        prova.assertLess(intero, TETTO, misura)
