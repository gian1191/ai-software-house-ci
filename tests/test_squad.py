"""Test per tools/squad.py con modello finto (mock)."""

from __future__ import annotations

import json
import unittest

from tools.squad import run_squad


class FakeModel:
    """Modello finto che restituisce risposte predefinite per ogni ruolo."""

    def __init__(self):
        self.calls = []

    def __call__(self, ruolo: str, messaggi: list[dict]) -> str:
        self.calls.append({"ruolo": ruolo, "messaggi": messaggi})
        user_content = next((m["content"] for m in messaggi if m["role"] == "user"), "")

        if ruolo == "Planner":
            return json.dumps({
                "sotto_domande": [
                    "Qual è la capitale della Francia?",
                    "Quanti abitanti ha Parigi?",
                    "Qual è la lingua ufficiale?"
                ]
            })
        elif ruolo == "Researcher":
            # Controlla se è il secondo passaggio (rifacimento)
            if "da rifare" in user_content or "rifare" in user_content:
                return json.dumps({
                    "risposte": [
                        {
                            "sotto_domanda": "Qual è la capitale della Francia?",
                            "risposta": "Parigi è la capitale della Francia.",
                            "fonti": ["contesto: Francia"]
                        }
                    ]
                })
            return json.dumps({
                "risposte": [
                    {
                        "sotto_domanda": "Qual è la capitale della Francia?",
                        "risposta": "Parigi è la capitale della Francia.",
                        "fonti": ["contesto: Francia"]
                    },
                    {
                        "sotto_domanda": "Quanti abitanti ha Parigi?",
                        "risposta": "Parigi ha 2,1 milioni di abitanti.",
                        "fonti": ["contesto: demografia"]
                    },
                    {
                        "sotto_domanda": "Qual è la lingua ufficiale?",
                        "risposta": "Il francese è la lingua ufficiale.",
                        "fonti": ["contesto: lingue"]
                    }
                ]
            })
        elif ruolo == "Skeptic":
            # Prima chiamata: segnala un errore grave su una sotto-domanda
            if "Errore" not in user_content:
                return json.dumps({
                    "problemi": [
                        {
                            "sotto_domanda": "Qual è la capitale della Francia?",
                            "tipo": "errore",
                            "dettaglio": "La risposta non cita la fonte esatta nel contesto."
                        }
                    ],
                    "gravi": True
                })
            # Seconda chiamata (dopo rifacimento): nessun problema grave
            return json.dumps({
                "problemi": [],
                "gravi": False
            })
        elif ruolo == "Synthesizer":
            return "La capitale della Francia è Parigi (2,1 milioni di abitanti). La lingua ufficiale è il francese. [Fonte: contesto fornito]"
        return ""


class TestSquad(unittest.TestCase):
    def test_run_squad_base(self):
        """Test base: squad completa senza errori gravi dello Skeptic."""
        fake = FakeModel()
        # Override Skeptic per non avere errori gravi
        def no_grave(ruolo, messaggi):
            if ruolo == "Skeptic":
                return json.dumps({"problemi": [], "gravi": False})
            return fake(ruolo, messaggi)

        risultato = run_squad(
            domanda="Parlami della Francia",
            contesto="Francia: capitale Parigi, 2,1M abitanti, lingua francese.",
            chiama_modello=no_grave
        )

        self.assertIn("planner", risultato)
        self.assertIn("researcher", risultato)
        self.assertIn("skeptic", risultato)
        self.assertIn("synthesizer", risultato)
        self.assertIn("final_answer", risultato)

        self.assertEqual(len(risultato["planner"]), 3)
        self.assertEqual(len(risultato["researcher"]), 3)
        self.assertFalse(risultato["skeptic"]["gravi"])
        self.assertIsInstance(risultato["final_answer"], str)
        self.assertGreater(len(risultato["final_answer"]), 0)

    def test_run_squad_con_rifacimento(self):
        """Test: Skeptic segnala errore grave → Researcher rifà la sotto-domanda."""
        fake = FakeModel()

        risultato = run_squad(
            domanda="Parlami della Francia",
            contesto="Francia: capitale Parigi, 2,1M abitanti, lingua francese.",
            chiama_modello=fake
        )

        # Verifica che Researcher sia stato chiamato due volte
        researcher_calls = [c for c in fake.calls if c["ruolo"] == "Researcher"]
        self.assertEqual(len(researcher_calls), 2, "Researcher deve essere chiamato due volte (prima + rifacimento)")

        # Verifica che Skeptic sia stato chiamato due volte
        skeptic_calls = [c for c in fake.calls if c["ruolo"] == "Skeptic"]
        self.assertEqual(len(skeptic_calls), 2, "Skeptic deve essere chiamato due volte")

        # La risposta finale deve esistere
        self.assertIn("final_answer", risultato)
        self.assertIsInstance(risultato["final_answer"], str)

    def test_run_squad_struttura_output(self):
        """Verifica che l'output abbia la struttura corretta."""
        fake = FakeModel()

        def no_grave(ruolo, messaggi):
            if ruolo == "Skeptic":
                return json.dumps({"problemi": [], "gravi": False})
            return fake(ruolo, messaggi)

        risultato = run_squad(
            domanda="Test",
            contesto="Contesto di test.",
            chiama_modello=no_grave
        )

        # Chiavi principali
        self.assertSetEqual(
            set(risultato.keys()),
            {"planner", "researcher", "skeptic", "synthesizer", "final_answer"}
        )

        # Planner: lista di stringhe
        self.assertIsInstance(risultato["planner"], list)
        self.assertTrue(all(isinstance(s, str) for s in risultato["planner"]))

        # Researcher: lista di dict con chiavi attese
        for r in risultato["researcher"]:
            self.assertIn("sotto_domanda", r)
            self.assertIn("risposta", r)
            self.assertIn("fonti", r)
            self.assertIsInstance(r["fonti"], list)

        # Skeptic: dict con problemi e gravi
        self.assertIsInstance(risultato["skeptic"], dict)
        self.assertIn("problemi", risultato["skeptic"])
        self.assertIn("gravi", risultato["skeptic"])
        self.assertIsInstance(risultato["skeptic"]["problemi"], list)
        self.assertIsInstance(risultato["skeptic"]["gravi"], bool)

        # Synthesizer e final_answer: stringhe
        self.assertIsInstance(risultato["synthesizer"], str)
        self.assertIsInstance(risultato["final_answer"], str)
        self.assertEqual(risultato["synthesizer"], risultato["final_answer"])


if __name__ == "__main__":
    unittest.main()
