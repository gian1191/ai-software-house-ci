import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_tutta


class FaseTettoTest(unittest.TestCase):
    def test_ultima_fase_e_il_tetto(self):
        self.assertEqual(pulizia_tutta.FASI[-1][1], pulizia_tutta._fase_tetto_runs)

    def test_la_fase_chiama_il_tetto_con_applica(self):
        with mock.patch("tools.pulizia_tutta.tetto_runs.passo", return_value=["Tolgo x."]) as passo:
            righe = pulizia_tutta._fase_tetto_runs(Path("."), "20261127", True, None)
        self.assertEqual(righe, ["Tolgo x."])
        passo.assert_called_once_with(Path("."), "20261127", applica=True)


if __name__ == "__main__":
    unittest.main()
