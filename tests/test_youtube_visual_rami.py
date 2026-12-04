"""youtube_tool.visual: scarico delle immagini e testo di accompagnamento, senza rete."""
import builtins
import unittest
from unittest import mock

from youtube_tool import visual


class Immagini(unittest.TestCase):
    def test_senza_certifi_usa_il_contesto_normale(self):
        vero = builtins.__import__

        def senza_certifi(nome, *a, **k):
            if nome == "certifi":
                raise ImportError(nome)
            return vero(nome, *a, **k)

        with mock.patch("builtins.__import__", side_effect=senza_certifi):
            self.assertIsNotNone(visual.ssl_context())

    def risposta(self, dati):
        finta = mock.MagicMock()
        finta.__enter__.return_value.read.return_value = dati
        return finta

    def test_immagine_scaricata_diventa_data_url(self):
        with mock.patch.object(visual.urllib.request, "urlopen", return_value=self.risposta(b"abc")):
            self.assertEqual(visual._fetch_image_as_base64("https://x/y.jpg"), "data:image/jpeg;base64,YWJj")

    def test_immagine_vuota_o_errore_di_rete_danno_none(self):
        with mock.patch.object(visual.urllib.request, "urlopen", return_value=self.risposta(b"")):
            self.assertIsNone(visual._fetch_image_as_base64("https://x/y.jpg"))
        with mock.patch.object(visual.urllib.request, "urlopen", side_effect=OSError("giù")):
            self.assertIsNone(visual._fetch_image_as_base64("https://x/y.jpg"))


class Materiale(unittest.TestCase):
    def test_titolo_e_trascrizione_presenti(self):
        with mock.patch.object(visual, "video_info", lambda u: {"title": "T", "description": "D"}), \
                mock.patch.object(visual, "get_transcript", lambda u, l: "parole"):
            testo = visual._material("https://youtu.be/x", "di cosa parla?")
        for pezzo in ("Domanda: di cosa parla?", "Titolo: T", "Descrizione: D", "Trascrizione: parole"):
            self.assertIn(pezzo, testo)

    def test_errori_dei_recuperi_non_fermano_il_testo(self):
        def rotto(*_):
            raise RuntimeError("no")
        with mock.patch.object(visual, "video_info", rotto), mock.patch.object(visual, "get_transcript", rotto):
            testo = visual._material("https://youtu.be/x", "domanda")
        self.assertIn("Trascrizione: non disponibile", testo)
        self.assertNotIn("Titolo", testo)


if __name__ == "__main__":
    unittest.main()
