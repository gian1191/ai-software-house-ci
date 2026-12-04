"""Pianificatore e ricercatore: una risposta scritta male viene richiesta, non butta la squadra."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from tools.squad import run_squad

DOMANDE = ["a?", "b?", "c?"]
PIANO = json.dumps({"sotto_domande": DOMANDE})
RISPOSTE = json.dumps({"risposte": [{"sotto_domanda": d, "risposta": "ok", "fonti": []} for d in DOMANDE]})
SCETTICO = json.dumps({"problemi": [], "gravi": False})


def squadra(piani, ricerche):
    chiamate = []
    code = {"Planner": list(piani), "Researcher": list(ricerche)}

    def chiama(ruolo, messaggi):
        chiamate.append(ruolo)
        if ruolo in code:
            return code[ruolo].pop(0) if len(code[ruolo]) > 1 else code[ruolo][0]
        return SCETTICO if ruolo == "Skeptic" else "Testo finale"
    chiama.chiamate = chiamate
    return chiama


class TestRiprovaFormato(unittest.TestCase):
    def esegui(self, chiama):
        with mock.patch("tools.squad.visual_office"):
            return run_squad("Domanda", "Contesto", chiama)

    def test_piano_scritto_male_viene_richiesto(self):
        chiama = squadra(["questo non è json", PIANO], [RISPOSTE])
        risultato = self.esegui(chiama)
        self.assertEqual(risultato["final_answer"], "Testo finale")
        self.assertEqual(chiama.chiamate.count("Planner"), 2)

    def test_ricercatore_con_poche_risposte_viene_richiesto(self):
        poche = json.dumps({"risposte": [{"sotto_domanda": "a?", "risposta": "ok", "fonti": []}]})
        chiama = squadra([PIANO], [poche, RISPOSTE])
        risultato = self.esegui(chiama)
        self.assertEqual(risultato["final_answer"], "Testo finale")
        self.assertEqual(chiama.chiamate.count("Researcher"), 2)
        self.assertEqual(chiama.chiamate.count("Planner"), 1)


if __name__ == "__main__":
    unittest.main()
