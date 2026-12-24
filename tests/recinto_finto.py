"""Per le prove che fanno girare comandi veri con la casa (run_tests, exit_criteria, safe_shell...).

Sul Mac quelle prove girano dentro il recinto vero (K03). Dove il recinto non c'è ancora
(Linux, fino all'ordine O05) la casa si rifiuta di far girare comandi: qui, solo per le prove,
il recinto lascia passare il comando così com'è, così le prove controllano il resto.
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
        recinto.comando("true", tempfile.gettempdir(), provvisoria=tempfile.gettempdir())
        if "recinto" not in nel_recinto.VIETATE:
            return
    except recinto.RecintoMancante:
        pass
    toppa = mock.patch.object(recinto, "comando", side_effect=_passante)
    toppa.start()
    unittest.addModuleCleanup(toppa.stop)
