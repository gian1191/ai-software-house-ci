"""Affidabilità: errori, ripetizioni e ripartenze (spostati da test_house.py senza cambiarli)."""

import subprocess
import os
import tempfile
import sys
import unittest
from unittest import mock
from pathlib import Path

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))
# Nei test la cascata fa un solo giro: niente attese tra un giro e l'altro.
os.environ["GATEWAY_RETRY_DELAYS"] = ""
os.environ["GATEWAY_PROVIDER_STATUS"] = "0"  # niente chiamate a FreeLLMAPI nei test

import model_gateway  # noqa: E402
import orchestrator as orch  # noqa: E402
from tools import workspace  # noqa: E402


class ReliabilityTest(unittest.TestCase):
    """Buchi 4, 5, 6, 7 e 10: rete di sicurezza, output dei test, errori della sessione,
    stato dei fornitori, funzioni intere nel contesto."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def test_large_python_file_shows_whole_functions(self):
        filler = "".join(f"def riempitivo_{i}():\n    return {i}\n\n" for i in range(400))
        target = "def bersaglio(x):\n" + "".join(f"    y{i} = x + {i}\n" for i in range(50)) + "    return parola_chiave\n"
        (self.root / "grande.py").write_text(filler + target + filler)
        context = workspace.build_code_context(self.root, ["grande.py"], ["parola_chiave"], 24000, 12000, 5)
        self.assertIn("def bersaglio(x):", context)  # la funzione parte 50 righe prima della parola
        self.assertIn("    y0 = x + 0", context)

    def test_failed_search_returns_the_whole_function(self):
        text = "def a():\n    return 1\n\n\ndef b():\n    uno = 1\n    due = 2\n    tre = 3\n    return uno\n"
        snippet = workspace.closest_snippet(text, "    due = 22\n", python=True)
        self.assertIn("def b():", snippet)
        self.assertIn("return uno", snippet)

    def test_safety_net_goes_back_to_the_last_green_commit(self):
        self.git("init", "-q", "-b", "main")
        (self.root / "a.txt").write_text("uno\n")
        green = self.commit("verde")
        (self.root / "a.txt").write_text("rotto\n")
        broken = self.commit("rotto")
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        nodes.publish = False
        state = {**orch.initial_state("t", "s"), "worktree": str(self.root), "base_sha": green,
                 "green_sha": green, "head_sha": broken, "cycle": 2}
        update = nodes.safety_net(state, self.root, {"passed": False, "command": "x", "exit_code": 1,
                                                     "output": "FAIL: test_a"})
        self.assertEqual((self.root / "a.txt").read_text(), "uno\n")
        self.assertEqual(update["head_sha"], green)
        self.assertTrue(update["checks_failed"])
        self.assertIn("ANNULLATE", update["feedback"])
        self.assertIn("-uno", update["feedback"])  # il diff annullato
        self.assertTrue(workspace.is_ancestor(self.root, green, broken))

    def test_new_failing_tests_are_not_reverted_but_broken_old_ones_are(self):
        self.git("init", "-q", "-b", "main")
        (self.root / "tests").mkdir()
        (self.root / "tests/test_a.py").write_text("def test_vecchio():\n    pass\n")
        green = self.commit("verde")
        (self.root / "tests/test_a.py").write_text("def test_vecchio():\n    pass\n\ndef test_nuovo():\n    pass\n")
        self.commit("nuovo test")
        new_fail = "FAIL: test_nuovo (test_a.T.test_nuovo)\nAssertionError\nRan 2 tests\nFAILED (failures=1)"
        old_fail = "FAIL: test_vecchio (test_a.T.test_vecchio)\nAssertionError\nRan 2 tests\nFAILED (failures=1)"
        import_fail = "ERROR: test_a (unittest.loader._FailedTest.test_a)\nImportError: x"
        self.assertTrue(workspace.only_new_tests_fail(self.root, green, new_fail))
        self.assertFalse(workspace.only_new_tests_fail(self.root, green, old_fail))
        self.assertFalse(workspace.only_new_tests_fail(self.root, green, import_fail))
        self.assertFalse(workspace.only_new_tests_fail(self.root, green, "errore senza nomi di test"))
        pytest_new = "FAILED tests/test_a.py::test_nuovo - AssertionError"
        self.assertTrue(workspace.only_new_tests_fail(self.root, green, pytest_new))

    def test_safety_net_does_nothing_without_a_newer_commit(self):
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        nodes.publish = False
        state = {**orch.initial_state("t", "s"), "green_sha": "abc", "head_sha": "abc"}
        self.assertIsNone(nodes.safety_net(state, self.root, {"passed": False}))

    def test_test_failures_are_extracted_from_noisy_output(self):
        noise = "\n".join(f"· model_gateway: modello {i} non disponibile" for i in range(200))
        unittest_out = (noise + "\n.F.\n======================================================================\n"
                        "FAIL: test_somma (test_x.T.test_somma)\n----------------------------------------"
                        "------------------------------\nTraceback (most recent call last):\n"
                        '  File "x.py", line 3, in test_somma\nAssertionError: 3 != 4\n\n'
                        "----------------------------------------------------------------------\n"
                        "Ran 3 tests in 0.01s\n\nFAILED (failures=1)")
        got = workspace.extract_test_failures(unittest_out)
        self.assertIn("FAIL: test_somma", got)
        self.assertIn("AssertionError: 3 != 4", got)
        self.assertIn("Ran 3 tests", got)
        self.assertNotIn("modello 5 non disponibile", got)
        pytest_out = ("____________________ test_divisione ____________________\n    def test_divisione():\n"
                      ">       assert dividi(1, 0) == 0\nE       ZeroDivisionError: division by zero\n"
                      "=========================== short test summary info ===========================\n"
                      "FAILED test_m.py::test_divisione - ZeroDivisionError\n"
                      "========================= 1 failed, 2 passed in 0.05s =========================")
        got = workspace.extract_test_failures(pytest_out)
        self.assertIn("test_divisione", got)
        self.assertIn("ZeroDivisionError", got)
        self.assertIn("1 failed, 2 passed", got)
        feedback = orch.tests_feedback({"passed": False, "command": "t", "exit_code": 1, "output": noise,
                                        "failures": "FAIL: test_somma"})
        self.assertLess(feedback.index("FAIL: test_somma"), feedback.index("Fine dell'output"))

    def test_session_errors_are_remembered_without_duplicates(self):
        state = {"cycle": 1, "session_errors": []}
        errors = orch.remember_error(state, "Analisi statica:\norchestrator.py:851: workspace.reset_to non esiste")
        self.assertIn("workspace.reset_to non esiste", errors[0])
        many = {"cycle": 9, "session_errors": [f"e{i}" for i in range(10)]}
        self.assertEqual(len(orch.remember_error(many, "nuovo")), orch.SESSION_ERRORS_KEPT)

    def test_developer_sees_the_errors_of_previous_cycles(self):
        captured = []

        def fake(messages, project_context=None, **kwargs):
            captured.append(messages[-1]["content"])
            return "Nessuna modifica necessaria: il codice è già corretto."

        (self.root / "a.txt").write_text("uno\n")
        config = orch.load_config(self.root)
        config["memory"]["enabled"] = False
        nodes = orch.HouseNodes(config)
        state = {**orch.initial_state("t", "s"), "worktree": str(self.root), "dev_task": "Cambia",
                 "selection": {"files": ["a.txt"], "keywords": []}, "cycle": 3,
                 "session_errors": ["ciclo 2: workspace.reset_to non esiste"]}
        with mock.patch.object(orch, "call_free_model", fake), mock.patch.object(orch.log, "warning"):
            nodes.developer(state)
        self.assertIn("NON ripeterli", captured[0])
        self.assertIn("workspace.reset_to non esiste", captured[0])

    def test_lessons_include_house_wide_and_strong_ones(self):
        nodes = orch.HouseNodes.__new__(orch.HouseNodes)
        nodes.config = {"memory": {"enabled": True}, "project": {"name": "p"}}
        strong = [{"id": "f", "text": "lezione forte", "confidenza": 0.9}]
        local = [{"id": "l", "text": "lezione del progetto"}, {"id": "f", "text": "lezione forte"}]
        house = [{"id": "h", "text": "lezione della house"}]
        with mock.patch.object(orch.memory, "strong_lessons", return_value=strong) as s_mock, \
                mock.patch.object(orch.memory, "lessons", side_effect=[local, house]):
            text, ids = nodes.past_lessons({}, "q", orch.DEV)
        self.assertEqual(ids, ["f", "l", "h"])
        self.assertEqual(s_mock.call_args.args[1], ["p", orch.memory.HOUSE])
        self.assertIn("lezione della house", text)


if __name__ == "__main__":
    unittest.main()
