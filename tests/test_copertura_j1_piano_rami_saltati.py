"""piano(): salta origin/HEAD e i rami che non sono origin/..., senza dipendere dal clone (in CI origin/HEAD può mancare)."""
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_automatica


class PianoSaltaRamiTest(unittest.TestCase):
    def test_origin_head_e_altri_remoti_si_saltano(self):
        with mock.patch.object(pulizia_automatica, "_run"), \
                mock.patch.object(pulizia_automatica, "_get_remote_branches", return_value=["origin/HEAD", "altro/x"]), \
                mock.patch.object(pulizia_automatica, "_get_open_prs", return_value=[]):
            self.assertEqual(pulizia_automatica.piano(Path(".")), [])
