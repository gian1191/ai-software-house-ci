"""Per le prove che fanno girare comandi veri con la casa (run_tests, exit_criteria, safe_shell...).

Dove il recinto c'è quelle prove girano dentro il recinto vero: sul Mac (K03) e su Linux con `bwrap`
(O05), quindi anche nei controlli di GitHub. Dove non c'è (un computer senza `bwrap`, o dove il sistema
non lo lascia partire) la casa si rifiuta di far girare comandi: qui, solo per le prove, il recinto
lascia passare il comando così com'è, così le prove controllano il resto.
Nei controlli di GitHub questo sostituto non deve servire mai: lo guarda tests/test_recinto_linux.py.
"""
import contextlib
import tempfile
import unittest
from pathlib import Path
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


def _in_una_provvisoria_comune(cartella) -> bool:
    vera = Path(cartella).resolve()
    comuni = [Path(c).resolve() for c in (*recinto.PROVVISORIE_COMUNI, *recinto.PROVVISORIE_COMUNI_LINUX)]
    return any(comune == vera or comune in vera.parents for comune in comuni)


def senza_recinto_se_la_casa_e_provvisoria(casa):
    """Da usare con `with`, solo per una prova che fa girare nel recinto un programma della casa.

    Prima di pubblicare, la casa prova i file in una copia dentro la cartella provvisoria in comune. Il recinto chiude
    quella cartella (K43), e con lei la copia: i programmi della casa lì dentro non si trovano. Lì il comando passa
    così com'è; in ogni altra cartella il recinto resta quello vero."""
    if not _in_una_provvisoria_comune(casa):
        return contextlib.nullcontext()
    return mock.patch.object(recinto, "comando", side_effect=_passante)
