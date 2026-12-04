"""imagegen: rami di rete e di ritaglio provati con servizi finti."""
import base64
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from PIL import Image

from tools import imagegen


class Resp:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


def png(larghezza, altezza, formato="JPEG"):
    uscita = io.BytesIO()
    Image.new("RGB", (larghezza, altezza), "blue").save(uscita, format=formato)
    return uscita.getvalue()


def risposta_gateway(larghezza, altezza):
    return Resp(json.dumps({"data": [{"b64_json": base64.b64encode(png(larghezza, altezza)).decode()}]}).encode())


def errore(codice, attesa=None):
    return urllib.error.HTTPError("u", codice, "x", {"Retry-After": attesa} if attesa else {}, None)


class GatewayTest(unittest.TestCase):
    def chiama(self, side_effect, larghezza=100, altezza=50, ambiente=None):
        env = {"FREELLMAPI_API_KEY": "k", **(ambiente or {})}
        with mock.patch.dict("os.environ", env), mock.patch("urllib.request.urlopen", side_effect=side_effect), \
                mock.patch("time.sleep") as dorme:
            return imagegen._from_gateway("un porto", larghezza, altezza, 10), dorme

    def test_senza_chiave_niente_gateway(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(imagegen._from_gateway("x", 10, 10, 5))

    def test_errore_diverso_da_429_ripiega(self):
        with self.assertLogs(imagegen.log, "WARNING"):
            dati, dorme = self.chiama([errore(500)])
        self.assertIsNone(dati)
        dorme.assert_not_called()

    def test_attesa_senza_intestazione_cresce_a_ogni_tentativo(self):
        dati, dorme = self.chiama([errore(503), errore(429, "non-numero"), risposta_gateway(100, 50)])
        self.assertIsNotNone(dati)
        self.assertEqual([c.args[0] for c in dorme.call_args_list], [20, 40])

    def test_quarto_tentativo_fallito_ripiega(self):
        with self.assertLogs(imagegen.log, "WARNING"):
            dati, _ = self.chiama([errore(429, "1")] * 4)
        self.assertIsNone(dati)

    def test_ritaglia_in_altezza_e_riduce_in_larghezza(self):
        dati, _ = self.chiama([risposta_gateway(400, 400)], larghezza=100, altezza=50)
        immagine = Image.open(io.BytesIO(dati))
        self.assertEqual(immagine.width, 100)
        self.assertEqual(immagine.height, 100 // 2)

    def test_immagine_gia_della_misura_giusta_resta(self):
        dati, _ = self.chiama([risposta_gateway(64, 32)], larghezza=64, altezza=32)
        self.assertEqual(Image.open(io.BytesIO(dati)).size, (64, 32))

    def test_usa_l_indirizzo_configurato(self):
        with mock.patch.dict("os.environ", {"FREELLMAPI_API_KEY": "k", "FREELLMAPI_BASE_URL": "http://x:1/v1/"}), \
                mock.patch("urllib.request.urlopen", return_value=risposta_gateway(64, 32)) as aperto:
            imagegen._from_gateway("a", 64, 32, 5)
        self.assertEqual(aperto.call_args.args[0].full_url, "http://x:1/v1/images/generations")


class ScaricaTest(unittest.TestCase):
    def scarica(self, urlopen, **kw):
        with tempfile.TemporaryDirectory() as t, mock.patch("urllib.request.urlopen", side_effect=urlopen), \
                mock.patch.object(imagegen, "_from_gateway", return_value=None), mock.patch("time.sleep") as dorme:
            dest = Path(t) / "sotto" / "a.jpg"
            risultato = imagegen.generate("un porto", str(dest), seed=7, **kw)
            return risultato, dest.read_bytes(), dorme

    def test_scarica_riprova_su_402_e_usa_il_seed(self):
        risultato, dati, dorme = self.scarica([errore(402), Resp(png(60, 60))])
        self.assertTrue(risultato.endswith("a.jpg"))
        self.assertTrue(dati.startswith(b"\xff\xd8"))
        dorme.assert_called_once_with(48)

    def test_scarica_riprova_su_502_e_senza_certifi(self):
        with mock.patch.dict("sys.modules", {"certifi": None}):
            _, _, dorme = self.scarica([errore(502), Resp(png(60, 60))])
        dorme.assert_called_once_with(12)

    def test_errore_non_riprovabile_si_propaga(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.scarica([errore(404)])

    def test_dopo_quattro_tentativi_si_propaga(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.scarica([errore(503)] * 4)

    def test_gateway_ha_la_precedenza(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(imagegen, "_from_gateway", return_value=b"IMG"):
            dest = Path(t) / "x.jpg"
            self.assertEqual(imagegen.generate("a", str(dest)), str(dest))
            self.assertEqual(dest.read_bytes(), b"IMG")


class ScenaTest(unittest.TestCase):
    def test_hero_e_non_hero(self):
        self.assertTrue(imagegen.is_hero_path("assets/Hero.jpg"))
        self.assertFalse(imagegen.is_hero_path("assets/piatto.jpg"))

    def test_foto_normale_non_riceve_la_scena(self):
        self.assertEqual(imagegen.align_with_task("un piatto", "alba al porto", "assets/piatto.jpg"), "un piatto")

    def test_scena_gia_presente_resta_com_e(self):
        self.assertEqual(imagegen.align_with_task("a sunrise harbor", "x", "assets/hero.jpg", "sunrise harbor"),
                         "a sunrise harbor")

    def test_scena_mancante_si_aggiunge(self):
        self.assertEqual(imagegen.align_with_task("una barca", "x", "assets/hero.jpg", "sunrise harbor"),
                         "una barca, sunrise harbor")

    def test_senza_scena_valgono_le_parole_italiane(self):
        testo = imagegen.align_with_task("una barca", "foto del porto all'alba", "assets/hero.jpg")
        self.assertIn("dawn", testo)
        self.assertIn("harbor", testo)
        self.assertEqual(imagegen.align_with_task("una barca", "nulla di che", "assets/hero.jpg"), "una barca")


if __name__ == "__main__":
    unittest.main()
