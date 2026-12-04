import unittest
import pathlib


class TestGate(unittest.TestCase):
    def test_chiede_test_true(self):
        from tools.gate import chiede_test
        self.assertTrue(chiede_test("scrivi i test per la nuova funzione"))
        self.assertTrue(chiede_test("aggiungi test unitari"))
        self.assertTrue(chiede_test("crea test di integrazione"))
        self.assertTrue(chiede_test("scrivi test per la nuova funzione"))
        self.assertTrue(chiede_test("implementa i test"))

    def test_chiede_test_false(self):
        from tools.gate import chiede_test
        self.assertFalse(chiede_test("i test esistenti passano"))
        self.assertFalse(chiede_test("aggiorna la documentazione"))
        self.assertFalse(chiede_test("rifattorizza il codice senza test"))
        self.assertFalse(chiede_test("i test passano"))
        self.assertFalse(chiede_test("test verdi"))

    def test_chiede_test_case_insensitive(self):
        from tools.gate import chiede_test
        self.assertTrue(chiede_test("SCRIVI I TEST"))
        self.assertTrue(chiede_test("Aggiungi Test Unitari"))
        self.assertFalse(chiede_test("I TEST ESISTENTI PASSANO"))

    def test_orchestrator_uses_chiede_test(self):
        orchestrator_path = pathlib.Path("orchestrator.py")
        content = orchestrator_path.read_text(encoding="utf-8")
        self.assertIn('chiede_test(state.get("task", ""))', content)
