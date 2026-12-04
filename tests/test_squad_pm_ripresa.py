"""La squadra del PM riprova dal passo fallito, senza rifare i passi già riusciti."""

from __future__ import annotations

import unittest
from unittest.mock import Mock

from tools.squad_pm import scrivi_con_squadra


def squadra_finta(fallisci_se):
    """Quattro ruoli in fila; solleva ValueError se la risposta dello scettico è quella sbagliata."""
    def run_squad(task, contesto, chiama_modello):
        chiama_modello("Planner", [{"role": "user", "content": "p"}])
        chiama_modello("Researcher", [{"role": "user", "content": "r"}])
        scettico = chiama_modello("Skeptic", [{"role": "user", "content": "s"}])
        if scettico == fallisci_se:
            raise ValueError("risposta dello scettico non valida")
        return {"final_answer": chiama_modello("Synthesizer", [{"role": "user", "content": "f"}])}
    return run_squad


class TestRipresa(unittest.TestCase):
    def prova(self, risposte_scettico, fallisci_se):
        conteggio = {}
        scettico = list(risposte_scettico)

        def chiama(ruolo, messaggi):
            conteggio[ruolo] = conteggio.get(ruolo, 0) + 1
            if ruolo == "Skeptic":
                return scettico.pop(0)
            return "testo " + ruolo
        emit, dormi = Mock(), Mock()
        risposta = scrivi_con_squadra("t", "c", chiama, squadra_finta(fallisci_se), emit,
                                      tentativi=3, pausa=30, dormi=dormi)
        return risposta, conteggio, emit, dormi

    def test_riparte_dal_passo_fallito_senza_rifare_i_precedenti(self):
        risposta, conteggio, emit, dormi = self.prova(["rotto", "buono"], fallisci_se="rotto")
        self.assertEqual(risposta, "testo Synthesizer")
        self.assertEqual(conteggio, {"Planner": 1, "Researcher": 1, "Skeptic": 2, "Synthesizer": 1})
        dormi.assert_called_once_with(30)

    def test_una_risposta_sbagliata_non_viene_ricordata(self):
        risposta, conteggio, _, _ = self.prova(["rotto", "rotto", "buono"], fallisci_se="rotto")
        self.assertEqual(risposta, "testo Synthesizer")
        self.assertEqual(conteggio["Skeptic"], 3)

    def test_dopo_tre_tentativi_senza_successo_restituisce_none(self):
        risposta, conteggio, _, dormi = self.prova(["rotto", "rotto", "rotto"], fallisci_se="rotto")
        self.assertIsNone(risposta)
        self.assertEqual(dormi.call_count, 2)

    def test_un_solo_tentativo_di_normale(self):
        run_squad = Mock(side_effect=ValueError("no"))
        dormi = Mock()
        chiama = Mock()
        self.assertIsNone(scrivi_con_squadra("t", "c", chiama, run_squad, Mock(), dormi=dormi))
        run_squad.assert_called_once_with("t", "c", chiama)
        dormi.assert_not_called()


if __name__ == "__main__":
    unittest.main()
