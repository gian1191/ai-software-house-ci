import sys
import types
import unittest
from unittest import mock

from tools import squad


class TokenRispostaRuoloTest(unittest.TestCase):
    def test_default_lascia_spazio_al_ragionamento(self):
        finto = types.ModuleType("model_gateway")
        finto.call_free_model = mock.Mock(return_value="ok")
        with mock.patch.dict(sys.modules, {"model_gateway": finto}):
            self.assertEqual(squad._default_chiamata_modello("Researcher", [{"role": "user", "content": "x"}]), "ok")
        self.assertEqual(finto.call_free_model.call_args.kwargs["max_tokens"], squad.TOKEN_RISPOSTA_RUOLO)
        self.assertGreater(squad.TOKEN_RISPOSTA_RUOLO, 1500)


if __name__ == "__main__":
    unittest.main()
