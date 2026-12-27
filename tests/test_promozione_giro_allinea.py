import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.senza_chiave_sonar import setUpModule  # noqa: F401
from tools import promozione_giro


class PromozioneGiroAllineaTest(unittest.TestCase):
    def passo(self, esito):
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
             mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
             mock.patch.object(promozione_giro, "sonar_dopo", return_value="sonar ok"), \
             mock.patch("tools.promozione_allinea.porta_main_in_sviluppo", return_value="allineato") as allinea:
            out = promozione_giro.passo(Path(d), ora=10000.0, promuovi_fn=lambda **k: esito)
        return out, allinea

    def test_dopo_la_promozione_porta_main_in_sviluppo(self):
        out, allinea = self.passo("promosso in main: abc")
        self.assertEqual(out[-1], "allineato")
        allinea.assert_called_once()

    def test_senza_promozione_non_allinea(self):
        out, allinea = self.passo("main è già uguale")
        allinea.assert_not_called()


if __name__ == "__main__":
    unittest.main()
