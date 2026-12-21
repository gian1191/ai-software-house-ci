"""La misura delle righe nuove tiene già il posto «suite»: le sue prove non devono rimettersi in coda."""
import contextlib
import types
import unittest
from pathlib import Path
from unittest import mock

from tests.test_sonar_copertura_ambiente import con_recinto_finto
from tools import sonar_copertura as sc


class SenzaDoppiaCoda(unittest.TestCase):
    def test_le_prove_partono_con_la_coda_spenta(self):
        con_recinto_finto(self)  # B42: la misura passa dal recinto
        ambienti = []

        def esegui(*_comando, **opzioni):
            ambienti.append(opzioni["env"])
            return types.SimpleNamespace(returncode=0 if len(ambienti) == 1 else 1,
                                         stdout="" if len(ambienti) == 1 else "No data to report.", stderr="")

        posto = mock.patch.object(sc.load_guard, "slot", lambda *a, **k: contextlib.nullcontext())
        with posto, mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(sc.misura_locale(Path("."), ["tests.x"], esegui=esegui), {})
        self.assertEqual(ambienti[0]["LOAD_GUARD_OFF"], "1")


if __name__ == "__main__":
    unittest.main()
