"""Ordine S34: il confronto fra due tempi resta giusto anche quando il computer è occupato o cambia passo.

Un guardiano sano resta verde e un lavoro lento davvero resta rosso, tutti e due con la macchina libera, con la macchina
occupata apposta, e con un orologio finto che imita i nuclei veloci e i nuclei lenti del Mac."""
import itertools
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import main_protetto as mp  # noqa: E402

from tests import rapporto_tempi  # noqa: E402

PEZZI = 4000
OCCUPA = "import os, time\nfine = time.time() + 120\npadre = os.getppid()\nwhile time.time() < fine and os.getppid() == padre: pass"


def _quadrato(testo):
    """Il lavoro finto lento davvero: per ogni lettera rilegge tutto il testo. Dieci volte tanto sul testo intero."""
    for _ in testo:
        for lettera in testo:
            lettera.lower()


def _sano(testo):
    """Un lavoro finto con poco margine: circa quattro volte tanto, come il caso «xargs» del guardiano."""
    _quadrato(testo)
    for _ in range(len(testo) * PEZZI // 5):
        "a".lower()


class _DuePassi:
    """L'orologio di un computer con nuclei veloci e lenti: sui lenti lo stesso lavoro segna quattro volte tanto."""

    def __init__(self):
        self.passo, self._visto, self._segna = 1, time.thread_time(), 0

    def vai(self, passo):
        self.thread_time()
        self.passo = passo

    def thread_time(self):
        ora = time.thread_time()
        self._segna, self._visto = self._segna + (ora - self._visto) * self.passo, ora
        return self._segna


class Base(unittest.TestCase):
    def setUp(self):
        # senza il minimo: su un computer molto veloce i lavori finti starebbero sotto, e un lento passerebbe per sano
        self._al_posto_di("MINIMO", 0)

    def _al_posto_di(self, nome, finto):
        cambio = mock.patch.object(rapporto_tempi, nome, finto)
        cambio.start()
        self.addCleanup(cambio.stop)

    def verde(self, lavoro, costruisci="a".__mul__, quanti=PEZZI, prima=None):
        rapporto_tempi.controlla_il_tempo(self, lavoro, costruisci, (quanti,), prima)

    def rosso(self, lavoro, prima=None):
        with self.assertRaisesRegex(AssertionError, r"4000 pezzi: .* volte tanto, il massimo è 6"):
            self.verde(lavoro, prima=prima)


class CambiaPasso(Base):
    """`passi` dice su quale nucleo gira ogni lettura: prima i dieci pezzi, poi il testo intero, e da capo."""

    def setUp(self):
        super().setUp()
        self.orologio = _DuePassi()
        self._al_posto_di("time", self.orologio)

    def _passi(self, pezzi, intero):
        giro = itertools.cycle([pezzi] * 10 + [intero])
        return lambda: self.orologio.vai(next(giro))

    def test_sano_verde_anche_se_il_testo_intero_va_sui_nuclei_lenti(self):
        self.verde(_sano, prima=self._passi(1, 4))

    def test_lento_rosso_anche_se_il_testo_intero_va_sui_nuclei_veloci(self):
        self.rosso(_quadrato, self._passi(4, 1))

    def test_cambio_a_meta_del_testo_intero(self):
        """All'inizio e alla fine il passo è lo stesso dei pezzi, in mezzo no: lo vede solo il metro che batte durante."""
        def cambia(lavoro, fuori, in_mezzo):
            def fai(testo):
                self.orologio.vai(in_mezzo if len(testo) == PEZZI else fuori)
                lavoro(testo)
                self.orologio.vai(fuori)
            return fai
        self.verde(cambia(_sano, 1, 4), prima=self._passi(1, 1))
        self.rosso(cambia(_quadrato, 4, 1), self._passi(4, 4))


class MacchinaOccupata(Base):
    """Tanti lavori quanti sono i nuclei, accesi solo per il tempo della prova: si spengono anche da soli."""

    def setUp(self):
        super().setUp()
        for _ in range(os.cpu_count() or 1):
            lavoro = subprocess.Popen([sys.executable, "-c", OCCUPA])
            self.addCleanup(lavoro.wait)
            self.addCleanup(lavoro.kill)

    def test_il_guardiano_di_oggi_resta_verde(self):
        for nome, testo in (("xargs", lambda n: "ls | $X " + "git a " * (n // 4)), ("parole", lambda n: "zz " + "$a " * n)):
            with self.subTest(testo=nome):
                self.verde(lambda comando: mp.decidi(comando, "ai/x"), testo, 1000, mp._blocchi_della_shell.cache_clear)

    def test_un_lavoro_lento_resta_rosso(self):
        for _ in range(3):
            self.rosso(_quadrato)


class Sveglia(Base):
    """Il metro batte con una sveglia: finita la misura è spenta, anche se il lavoro si rompe."""

    def test_spenta_anche_dopo_un_errore(self):
        with self.assertRaises(ZeroDivisionError):
            self.verde(lambda testo: 1 / 0)
        self.assertEqual(signal.getitimer(signal.ITIMER_PROF), (0, 0))
        os.kill(os.getpid(), signal.SIGPROF)  # un segnale in ritardo non spegne le prove


if __name__ == "__main__":
    unittest.main()
