"""Un modello sparito dall'elenco del servizio (404) si salta subito e si lascia a riposo per ore."""

import time
import unittest
from types import SimpleNamespace
from unittest import mock

import httpx
import openai

from tests.progetto_mio import setUpModule, tearDownModule  # noqa: F401
import model_gateway


def errore(codice):
    risposta = httpx.Response(codice, request=httpx.Request("POST", "http://prova"))
    return openai.APIStatusError("prova", response=risposta, body=None)


class TestModelloSparito(unittest.TestCase):
    def test_404_vuol_dire_modello_sparito(self):
        self.assertTrue(model_gateway._model_missing(errore(404)))
        self.assertFalse(model_gateway._model_missing(errore(429)))
        self.assertFalse(model_gateway._model_missing(ValueError("x")))

    def test_il_modello_sparito_si_salta_e_va_a_riposo(self):
        messaggio = SimpleNamespace(content="ok", tool_calls=None)
        buono = mock.Mock(headers={})
        buono.parse.return_value = SimpleNamespace(choices=[SimpleNamespace(message=messaggio)], usage=None)
        client = mock.Mock()
        client.chat.completions.with_raw_response.create.side_effect = [errore(404), buono]
        with mock.patch.object(model_gateway, "_get_client", return_value=client), \
                mock.patch.object(model_gateway, "_save_cooldowns"), \
                mock.patch.object(model_gateway, "_notify_office"), \
                mock.patch.object(model_gateway, "_record_usage"), \
                mock.patch.dict(model_gateway._cooldown_until, clear=True):
            risposta = model_gateway._complete_once([{"role": "user", "content": "ciao"}], ["sparito", "vivo"])
            self.assertEqual(risposta.content, "ok")
            self.assertGreaterEqual(model_gateway._cooldown_until["sparito"], time.time() + 1700)


if __name__ == "__main__":
    unittest.main()
