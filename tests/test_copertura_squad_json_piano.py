import json
import unittest
from unittest import mock

from tests.test_squad import FakeModel
from tools import squad


class TestEstraiJson(unittest.TestCase):
    def test_blocco_json_recintato(self):
        self.assertEqual(squad._estrai_json('testo ```json\n{"a": 1}\n``` fine'), {"a": 1})

    def test_blocco_recintato_rotto_poi_graffe_valide(self):
        self.assertEqual(squad._estrai_json('```json\n{"a": }\n``` e poi {"b": 2}'), {"b": 2})

    def test_graffe_bilanciate_ma_non_json_e_nessun_json(self):
        with self.assertRaises(ValueError):
            squad._estrai_json("solo {non json} qui")


class PianoStrano(FakeModel):
    """Planner: prima un piano di forma sbagliata, poi uno buono."""

    def __init__(self):
        super().__init__()
        self.piani = iter([json.dumps({"sotto_domande": "una stringa"}),
                           json.dumps({"sotto_domande": ["uno?", "due?", "tre?"]})])

    def __call__(self, ruolo, messaggi):
        if ruolo == "Planner":
            self.calls.append({"ruolo": ruolo, "messaggi": messaggi})
            return next(self.piani)
        return super().__call__(ruolo, messaggi)


class TestRunSquad(unittest.TestCase):
    def test_piano_sbagliato_si_rifa_e_modello_di_default(self):
        modello = PianoStrano()
        import model_gateway
        with mock.patch.object(model_gateway, "call_free_model",
                               side_effect=lambda m, project_context=None, **k: modello(project_context["name"], m)):
            esito = squad.run_squad("Domanda?", "contesto")
        self.assertEqual(esito["planner"], ["uno?", "due?", "tre?"])
        self.assertEqual(sum(1 for c in modello.calls if c["ruolo"] == "Planner"), 2)


if __name__ == "__main__":
    unittest.main()
