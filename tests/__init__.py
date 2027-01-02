# Package marker per tests
import tools  # noqa: F401  anche una prova che non usa tools/ parte senza notifiche vere
from tests import nel_recinto

nel_recinto.prepara()  # S22: già dentro il recinto, `ps` e i server hanno un sostituto; fuori non cambia niente


def _casa_accesa_nelle_prove() -> None:
    """O45: le prove non leggono l'interruttore vero di questo computer, solo quelli finti che si scrivono da sole."""
    from pathlib import Path

    from tools import ferma_tutto
    vero = ferma_tutto._testo
    ferma_tutto._testo = lambda runs: None if Path(runs) == ferma_tutto.RUNS else vero(runs)


_casa_accesa_nelle_prove()


def _senza_portachiavi_vero() -> None:
    """O51: le prove non chiedono biglietti al portachiavi vero di questo computer (Oracle), solo a quelli finti."""
    from tools import portachiavi
    portachiavi.INSTALLATO = ()


_senza_portachiavi_vero()


def _senza_pulizie_di_git() -> None:
    """S39: i depositi creati dalle prove nascono con le pulizie di git spente."""
    import os

    from tests.senza_pulizie_di_git import FOGLIO
    os.environ.update(FOGLIO)


_senza_pulizie_di_git()
