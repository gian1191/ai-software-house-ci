import os
import unittest
from unittest import mock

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
        # K99: sul Mac il sistema accende di continuo processi suoi senza padre, che allo scadere sarebbero un
        # dubbio (codice 125); qui si guarda solo il codice del tempo scaduto, il dubbio ha le sue prove.
        with mock.patch.dict(os.environ, {"LOAD_GUARD_LIMITE_SECONDI": "1"}), \
                mock.patch.object(limite_tempo, "_orfani_nuovi", return_value=[]):
            codice = load_guard.main(["run", "suite", "--", "sleep", "30"])
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)


if __name__ == "__main__":
    unittest.main()
