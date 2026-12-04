"""Lo scettico è obbligatorio: se risponde male gli si richiede la risposta, non si salta."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from tools.squad import run_squad

DOMANDE = ["a?", "b?", "c?"]


def squadra(risposte_scettico):
    chiamate = []
    scettico = list(risposte_scettico)

    def chiama(ruolo, messaggi):
        chiamate.append(ruolo)
        if ruolo == "Planner":
            return json.dumps({"sotto_domande": DOMANDE})
        if ruolo == "Researcher":
            return json.dumps({"risposte": [{"sotto_domanda": d, "risposta": "ok", "fonti": []} for d in DOMANDE]})
        if ruolo == "Skeptic":
            return scettico.pop(0) if len(scettico) > 1 else scettico[0]
        return "Testo finale"
    chiama.chiamate = chiamate
    return chiama


class TestScetticoRiprova(unittest.TestCase):
    def esegui(self, chiama):
        with mock.patch("tools.squad.visual_office"):
            return run_squad("Domanda", "Contesto", chiama)

    def test_risposta_rotta_viene_richiesta_e_la_squadra_arriva_in_fondo(self):
        chiama = squadra(["boh", json.dumps({"problemi": [], "gravi": False})])
        risultato = self.esegui(chiama)
        self.assertEqual(risultato["final_answer"], "Testo finale")
        self.assertEqual(chiama.chiamate.count("Skeptic"), 2)

    def test_lo_scettico_non_si_salta_mai(self):
        chiama = squadra(["boh"])
        with self.assertRaises(ValueError):
            self.esegui(chiama)
        self.assertEqual(chiama.chiamate.count("Skeptic"), 3)
        self.assertNotIn("Synthesizer", chiama.chiamate)


if __name__ == "__main__":
    unittest.main()
