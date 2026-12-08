"""Rami rimasti scoperti di imagegen e qa_tools."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import PIL.Image

from tools import imagegen
from tools import qa_tools as qa
from tests import test_qa_tools_mobile_finto as mobile
from tests.blocco_sorgente import blocco_che_comincia_con


class ImagegenRamiTest(unittest.TestCase):
    def test_risposta_senza_testo(self):
        self.assertEqual(imagegen.parse_image_requests(""), [])

    def test_scaricamento_senza_tentativi_e_risposta_vuota(self):
        # con zero tentativi il lettore di default restituisce byte vuoti, e la generazione lo segnala
        with tempfile.TemporaryDirectory() as t, mock.patch.object(imagegen, "_from_gateway", return_value=None), \
                mock.patch.object(imagegen, "range", lambda n: iter(()), create=True):
            with self.assertRaises(ValueError):
                imagegen.generate("a cat", Path(t) / "assets" / "x.jpg")

    def test_cartella_che_porta_fuori_dal_progetto(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t) / "progetto"
            radice.mkdir()
            fuori = Path(t) / "fuori"
            fuori.mkdir()
            (radice / "assets").symlink_to(fuori)
            esito = imagegen.fulfil_image_requests(radice, [("assets/a.png", "una foto di prova")],
                                                   generate_fn=mock.MagicMock())
        self.assertIn("fuori dal progetto", esito[0])


class QaRamiTest(unittest.TestCase):
    def test_senza_resampling_si_usa_lanczos_di_pillow(self):
        blocco = blocco_che_comincia_con(qa.__file__, "try:\n    from PIL.Image import Resampling")
        resampling = PIL.Image.Resampling
        del PIL.Image.Resampling
        try:
            spazio: dict = {"Image": PIL.Image}
            exec(blocco, spazio)
        finally:
            PIL.Image.Resampling = resampling
        self.assertEqual(spazio["LANCZOS"], PIL.Image.LANCZOS)

    def test_attesa_di_sonar_dorme_prima_di_riprovare(self):
        commit = mock.MagicMock()
        commit.get_check_runs.return_value = []
        commit.get_combined_status.return_value.statuses = []
        repo = mock.MagicMock()
        repo.get_commit.return_value = commit
        with mock.patch.object(qa.time, "monotonic", side_effect=[0, 1, 99]), \
                mock.patch.object(qa.time, "sleep") as sleep:
            esito = qa._wait_sonar_check(repo, "abcdef123", 10, 3)
        self.assertFalse(esito["ok"])
        sleep.assert_called_once_with(3)


class SoloBundleTest(mobile.Base):
    finto_appium = mobile.SessioneTest.finto_appium
    avvia = mobile.SessioneTest.avvia

    def test_solo_bundle(self):
        self.avvia(bundle_id="com.esempio.app")


if __name__ == "__main__":
    unittest.main()
