"""Lo strumento che richiede la risposta allo stesso ruolo, dicendo cosa non andava."""

from __future__ import annotations

import unittest

from tools.squad import _chiedi_json, _con_lista


def modello(risposte):
    chiamate = []

    def chiama(ruolo, messaggi):
        chiamate.append((ruolo, messaggi))
        return risposte[min(len(chiamate), len(risposte)) - 1]
    chiama.chiamate = chiamate
    return chiama


class TestChiediJson(unittest.TestCase):
    def test_risposta_buona_una_sola_chiamata(self):
        chiama = modello(['{"a": [1]}'])
        self.assertEqual(_chiedi_json(chiama, "Planner", [{"role": "user", "content": "x"}], _con_lista("a")), {"a": [1]})
        self.assertEqual(len(chiama.chiamate), 1)

    def test_risposta_rotta_si_richiede_dicendo_cosa_non_andava(self):
        chiama = modello(["non è json", '{"a": [1]}'])
        dati = _chiedi_json(chiama, "Planner", [{"role": "user", "content": "x"}], _con_lista("a"))
        self.assertEqual(dati, {"a": [1]})
        self.assertEqual(len(chiama.chiamate), 2)
        ultimo_messaggio = chiama.chiamate[1][1][-1]["content"]
        self.assertIn("non andava bene", ultimo_messaggio)

    def test_controllo_che_non_passa_fa_richiedere(self):
        chiama = modello(['{"a": 5}', '{"a": []}'])
        self.assertEqual(_chiedi_json(chiama, "Planner", [], _con_lista("a")), {"a": []})
        self.assertEqual(len(chiama.chiamate), 2)

    def test_dopo_tre_tentativi_alza_errore(self):
        chiama = modello(["no"])
        with self.assertRaises(ValueError):
            _chiedi_json(chiama, "Skeptic", [], _con_lista("a"))
        self.assertEqual(len(chiama.chiamate), 3)


if __name__ == "__main__":
    unittest.main()
