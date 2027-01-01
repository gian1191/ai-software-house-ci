import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: E402,F401
import model_gateway  # noqa: E402


def finta(testo):
    scelta = mock.Mock()
    scelta.message = mock.Mock(content=testo, tool_calls=None)
    risposta = mock.Mock(choices=[scelta], usage=mock.Mock(prompt_tokens=1, completion_tokens=1, total_tokens=2))
    return mock.Mock(headers={}, parse=mock.Mock(return_value=risposta))


class TestGatewayScartaSpazzatura(unittest.TestCase):
    def test_passa_al_modello_dopo_e_mette_il_primo_a_riposo(self):
        model_gateway._cooldown_until.clear()
        with mock.patch.dict(os.environ, {"GATEWAY_RETRY_DELAYS": ""}), \
             mock.patch.object(model_gateway, "_save_cooldowns"), \
             mock.patch.object(model_gateway, "_client") as client:
            client.chat.completions.with_raw_response.create.side_effect = [
                finta("DepthScriptsでしょうeszt"), finta("Ecco la risposta normale."),
            ]
            messaggi = [{"role": "user", "content": "Ciao, scrivi una modifica."}]
            risultato = model_gateway._complete(messaggi, ["modello-a", "modello-b"])
        self.assertEqual(risultato.content, "Ecco la risposta normale.")
        self.assertIn("modello-a", model_gateway._cooldown_until)
        model_gateway._cooldown_until.clear()


if __name__ == "__main__":
    unittest.main()
