"""Per le prove che fanno girare comandi veri con la casa (run_tests, exit_criteria, safe_shell...).

Dove il recinto c'è quelle prove girano dentro il recinto vero: sul Mac (K03) e su Linux con `bwrap`
(O05), quindi anche nei controlli di GitHub. Dove non c'è (un computer senza `bwrap`, o dove il sistema
non lo lascia partire) la casa si rifiuta di far girare comandi: qui, solo per le prove, il recinto
lascia passare il comando così com'è, così le prove controllano il resto.
Nei controlli di GitHub questo sostituto non deve servire mai: lo guarda tests/test_recinto_linux.py.
"""
import tempfile
import unittest
from unittest import mock

from tests import nel_recinto
from tools import recinto


def _passante(cmd, worktree, piattaforma=None, *, scorta=None, **_):
    return ["/bin/sh", "-c", cmd] if isinstance(cmd, str) else list(cmd)


def senza_recinto_dove_manca():
    """Da chiamare in setUpModule: dove il recinto manca, lo sostituisce fino alla fine del modulo.

    S22: anche dove le prove girano già chiuse nel recinto. Lì il Mac non ne accende un altro, e quello di fuori
    chiude già anche questi comandi."""
    try:
        # Una cartella vuota: il recinto di Linux guarda che cosa c'è nel lavoro, e la provvisoria in comune è grande.
        with tempfile.TemporaryDirectory() as vuota:
            recinto.comando("true", vuota, provvisoria=vuota)
        if "recinto" not in nel_recinto.VIETATE:
            return
    except recinto.RecintoMancante:
        pass
    toppa = mock.patch.object(recinto, "comando", side_effect=_passante)
    toppa.start()
    unittest.addModuleCleanup(toppa.stop)
