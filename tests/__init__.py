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


def _senza_il_si_vero() -> None:
    """O53: le prove non guardano se su questo computer il sì per main è obbligatorio davvero, solo i fogli finti."""
    from pathlib import Path

    from tools import si_per_main
    si_per_main.FOGLIO = Path("/foglio-che-non-c-e")


_senza_il_si_vero()


def _senza_portachiavi_vero() -> None:
    """O51: le prove non chiedono biglietti al portachiavi vero di questo computer (Oracle), solo a quelli finti."""
    from tools import portachiavi
    portachiavi.INSTALLATO = ()


_senza_portachiavi_vero()
