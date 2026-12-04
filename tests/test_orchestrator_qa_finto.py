"""Prove del nodo QA di orchestrator: verdetto, riprova, note, suite intera prima di approvare."""
import contextlib
import json
import unittest
from unittest import mock

import orchestrator as orch


def nodi(**config):
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = {"tests": {"command": "pytest", "timeout": 5}, **config}
    n.context, n.roles, n.publish, n.mobile_on, n.qa_checklist = {}, {}, False, False, True
    n.prompts = {orch.QA: "QA"}
    n.noted_checks = set()
    return n


def stato(**extra):
    base = {**orch.initial_state("Aggiungi la funzione", "s"), "worktree": "/tmp/wt", "base_sha": "b", "head_sha": "h",
            "test_report": {"passed": True, "command": "c", "output": "ok"}, "sonar_report": {}, "dev_task": "fai"}
    base.update(extra)
    return base


APPROVATO = json.dumps({"approved": True, "feedback": "tutto bene"})
RESPINTO = json.dumps({"approved": False, "feedback": "manca roba",
                       "issues": [{"gravita": "ALTO", "problema": "manca la parte B"}, "non un dict"]})
SOLO_NOTE = json.dumps({"approved": False, "feedback": "dettagli",
                        "issues": [{"gravita": "BASSO", "problema": "nome poco chiaro"}]})


class QaTest(unittest.TestCase):
    def corri(self, risposte, st=None, n=None, **patch):
        n = n or nodi()
        risposte = iter(risposte)
        chiamate = []

        def ask(ruolo, messaggi, **k):
            chiamate.append(messaggi)
            return next(risposte)
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(orch.workspace, "review_diff", return_value="diff"))
            pila.enter_context(mock.patch.object(orch.workspace, "missing_tests", return_value=patch.pop("missing_tests", False)))
            pila.enter_context(mock.patch.object(orch, "visual_office", mock.MagicMock()))
            pila.enter_context(mock.patch.object(n, "ask", side_effect=ask, create=True))
            pila.enter_context(mock.patch.object(n, "past_lessons", return_value=("", []), create=True))
            pila.enter_context(mock.patch.object(n, "skills_for", return_value=patch.pop("guida", ""), create=True))
            for nome, valore in patch.items():
                pila.enter_context(mock.patch.object(orch.workspace, nome, valore))
            return n.qa(st or stato()), chiamate

    def test_approvato(self):
        update, chiamate = self.corri([APPROVATO])
        self.assertTrue(update["approved"])
        self.assertEqual(update["feedback"], "")
        self.assertEqual(update["issues"], [])
        self.assertEqual(len(chiamate), 1)

    def test_guida_nel_prompt(self):
        update, chiamate = self.corri([APPROVATO], guida="Segui la skill X")
        self.assertIn("Segui la skill X", chiamate[0][0]["content"] + str(chiamate[0]))

    def test_risposta_in_prosa_richiede_il_json_una_volta(self):
        update, chiamate = self.corri(["Mi sembra tutto a posto.", APPROVATO])
        self.assertEqual(len(chiamate), 2)
        self.assertTrue(update["approved"])
        update, chiamate = self.corri(["prosa", "ancora prosa"])
        self.assertEqual(len(chiamate), 2)

    def test_respinto_porta_i_problemi_strutturati(self):
        update, _ = self.corri([RESPINTO])
        self.assertFalse(update["approved"])
        self.assertEqual(update["issues"], [{"gravita": "ALTO", "problema": "manca la parte B"}])
        self.assertEqual(update["stalled"], 0)
        self.assertTrue(update["session_errors"])

    def test_nessun_progresso_aumenta_lo_stallo(self):
        update, _ = self.corri([RESPINTO], stato(qa_seen_sha="h", stalled=1))
        self.assertEqual(update["stalled"], 2)

    def test_respinto_senza_problemi_gravi_diventa_note(self):
        update, _ = self.corri([SOLO_NOTE])
        self.assertFalse(update["approved"])
        self.assertIn("nome poco chiaro", update["feedback"])
        self.assertEqual(update["notes_rounds"], 1)

    def test_note_non_bloccanti_tornano_al_developer(self):
        con_note = json.dumps({"approved": True, "feedback": "ok", "issues": [{"gravita": "BASSO", "problema": "x"}]})
        update, _ = self.corri([con_note])
        self.assertFalse(update["approved"])
        self.assertIn("non deve restare nessun problema aperto", update["feedback"])
        update, _ = self.corri([con_note], stato(notes_rounds=orch.NOTES_ROUNDS))
        self.assertTrue(update["approved"])
        self.assertIn("BASSO", update["qa_notes"])

    def test_task_che_chiede_test_senza_test_viene_respinto(self):
        st = stato(task="Aggiungi la funzione con i test unitari")
        update, _ = self.corri([APPROVATO], st, missing_tests=True)
        self.assertFalse(update["approved"])
        self.assertIn("nessun file di test", update["feedback"])

    def test_suite_intera_prima_di_approvare(self):
        st = stato(suite_parziale=True)
        update, _ = self.corri([APPROVATO], st, run_tests=lambda *a, **k: {"passed": True, "output": "ok", "command": "c"})
        self.assertTrue(update["approved"])
        self.assertEqual(update["suite_parziale"], False)
        self.assertEqual(update["suite_sha"], "h")
        update, _ = self.corri([APPROVATO], st, run_tests=lambda *a, **k: {"passed": False, "output": "rotto", "command": "c", "exit_code": 1})
        self.assertFalse(update["approved"])
        self.assertIn("suite intera fallisce", update["feedback"])

    def test_con_simulatore_usa_l_ispezione_mobile(self):
        n = nodi()
        n.mobile_on = True
        with mock.patch.object(n, "mobile_inspection", return_value=APPROVATO, create=True) as mobile:
            update, chiamate = self.corri([], n=n)
        mobile.assert_called_once()
        self.assertEqual(update["visual_report"], "tutto bene")


if __name__ == "__main__":
    unittest.main()
