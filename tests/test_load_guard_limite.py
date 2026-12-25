import os
import tempfile
import unittest
from unittest import mock

from tests.test_limite_tempo import _conta_solo_il_lavoro
from tools import limite_tempo, load_guard


class LoadGuardLimiteTest(unittest.TestCase):
    def test_predefiniti(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LOAD_GUARD_LIMITE_SECONDI", None)
            self.assertEqual(load_guard.secondi_massimi("suite"), 5400)
            self.assertEqual(load_guard.secondi_massimi("ricerca"), 1800)

    def test_variabile_valida_e_non_valida(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_LIMITE_SECONDI": "7"}):
            self.assertEqual(load_guard.secondi_massimi("suite"), 7)
        with mock.patch.dict(os.environ, {"LOAD_GUARD_LIMITE_SECONDI": "abc"}):
            self.assertEqual(load_guard.secondi_massimi("suite"), 5400)

    def test_comando_bloccato_torna_124(self):
        # Un posto suo: lanciata a mano, la prova non si mette in fila dietro a una suite vera del computer.
        with tempfile.TemporaryDirectory() as posti, _conta_solo_il_lavoro(), \
                mock.patch.dict(os.environ, {"LOAD_GUARD_LIMITE_SECONDI": "1", "LOAD_GUARD_DIR": posti}):
            codice = load_guard.main(["run", "suite", "--", "sleep", "30"])
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)


if __name__ == "__main__":
    unittest.main()
