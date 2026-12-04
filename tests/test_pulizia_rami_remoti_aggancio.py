"""La pulizia tutta lancia la fase dei rami su GitHub, dopo le sessioni da archiviare."""
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_remoti, pulizia_tutta


class AggancioTest(unittest.TestCase):
    def test_fase_dopo_l_archivio(self):
        nomi = [nome for nome, _ in pulizia_tutta.FASI]
        self.assertEqual(nomi.index("rami su GitHub"), nomi.index("sessioni da archiviare") + 1)

    def test_la_fase_chiama_il_modulo(self):
        fase = dict(pulizia_tutta.FASI)["rami su GitHub"]
        with mock.patch.object(pulizia_rami_remoti, "fase", return_value=["riga"]) as finta:
            self.assertEqual(fase(Path("."), "oggi", True, None), ["riga"])
        finta.assert_called_once_with(Path("."), "oggi", True, None)


if __name__ == "__main__":
    unittest.main()
