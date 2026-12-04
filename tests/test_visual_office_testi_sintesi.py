"""visual_office: prompt salvati, chiamate ai modelli, diff e testi di sintesi dei nodi (casi rari)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import visual_office as vo


class PromptTest(unittest.TestCase):
    def test_immagini_tolte_dai_prompt(self):
        puliti = vo._strip_images([{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}},
                                                                "non dict", {"type": "text", "text": "t"}]},
                                   "non un messaggio", {"role": "user", "content": "testo"}])
        self.assertEqual(puliti[0]["content"][0]["image_url"], "[immagine omessa]")
        self.assertEqual(len(puliti[0]["content"]), 2)
        self.assertEqual(puliti[1], "non un messaggio")
        self.assertEqual(vo._strip_images(None), [])

    def test_salva_il_prompt(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(vo, "_active", True), \
                mock.patch.object(vo, "RUNS_DIR", Path(t)), mock.patch.dict(vo._session, {"session": "s1"}, clear=True):
            percorso = vo.save_prompt([{"role": "user", "content": "x"}], response="r", model="m")
            self.assertTrue(percorso.startswith("llm/"))
            self.assertEqual(json.loads((Path(t) / "s1" / percorso).read_text())["response"], "r")
            self.assertIsNone(vo.save_prompt([], response="r"))
            with mock.patch.object(Path, "write_text", side_effect=OSError("no")):
                self.assertIsNone(vo.save_prompt([{"role": "user", "content": "x"}]))

    def test_chiamata_al_modello(self):
        with mock.patch.object(vo, "_active", False), mock.patch.object(vo, "emit") as emit:
            vo.llm_call(model="m")
        emit.assert_not_called()
        with mock.patch.object(vo, "_active", True), mock.patch.object(vo, "emit") as emit, \
                mock.patch.object(vo, "save_prompt", return_value="llm/x.json"):
            vo.llm_call(model="m", seconds=2.4, failures=["a", "b"], messages=[{"role": "user", "content": "x"}])
            vo.llm_call(model="m", ok=False, failures=["a"])
        self.assertIn("ha provato prima altri 2 modelli", emit.call_args_list[0].args[2])
        self.assertIn("Nessun modello ha risposto", emit.call_args_list[1].args[2])
        self.assertEqual(vo.format_llm_log("m", 1.2, [], True), "🧠 Il modello m ha risposto in 1 s")


class DiffTest(unittest.TestCase):
    def test_git_che_non_parte(self):
        with mock.patch.object(vo.subprocess, "run", side_effect=OSError("no")):
            self.assertEqual(vo._git("/x", "status"), "")

    def test_diff_tra_due_commit(self):
        self.assertEqual(vo._diff_info("", "a", "b"), {})
        self.assertEqual(vo._diff_info("/w", "a", "a"), {})
        uscite = {"--numstat": "3\t1\tf.py\nsolo-riga", "diff": "x" * (vo.DIFF_LIMIT + 5)}
        with mock.patch.object(vo, "_git", side_effect=lambda w, *a: uscite["--numstat"] if "--numstat" in a else uscite["diff"]):
            info = vo._diff_info("/w", "a", "b")
        self.assertEqual(info["files"][0], {"path": "f.py", "added": "3", "removed": "1"})
        self.assertTrue(info["diff"].endswith("[… diff tagliato …]"))
        with mock.patch.object(vo, "_git", return_value=""):
            self.assertEqual(vo._diff_info("/w", "a", "b"), {})

    def test_test_ridotti(self):
        self.assertIsNone(vo._small_tests(None))
        piccolo = vo._small_tests({"passed": True, "output": "x" * 4000})
        self.assertEqual((piccolo["passed"], len(piccolo["output"])), (True, 3000))


class TitoliTest(unittest.TestCase):
    def test_elenco_lungo_tagliato_al_trattino(self):
        testo = "Sistemare la pagina " + "con molta cura " * 10 + "- Primo punto - Secondo punto"
        self.assertNotIn("Primo punto", vo.step_title(testo))


class ControlliTest(unittest.TestCase):
    def test_conteggi(self):
        self.assertEqual(vo._test_counts({"output": "3 passed, 1 failed, 2 errors"}), "3 superati, 1 falliti, 2 in errore")
        self.assertEqual(vo._test_counts({}), "")

    def test_test_non_eseguiti_e_sonar_non_controllato(self):
        t = vo.checks_text({"test_report": {"skipped": "nessun comando"}, "sonar_report": {"skipped": "niente token"}})
        self.assertIn("test non eseguiti: nessun comando", t)
        self.assertIn("SonarCloud non controllato: niente token", t)

    def test_test_superati_e_falliti_con_nomi(self):
        self.assertIn("test superati (5 superati)", vo.checks_text({"test_report": {"passed": True, "output": "5 passed"}}))
        t = vo.checks_text({"checks_failed": True, "test_report": {"passed": False, "output": "1 failed",
                                                                  "failures": "FAILED tests/a.py::test_x\nFAILED tests/a.py::test_x"}})
        self.assertIn("test falliti (1 falliti): tests/a.py::test_x", t)
        self.assertTrue(t.startswith("❌ Controlli falliti"))

    def test_sonar_informativo_approvato_e_bocciato(self):
        info = vo.checks_text({"sonar_report": {"informational": True, "quality_gate": "ERROR", "bugs": 2,
                                                "vulnerabilities": 1, "branch": "main"}})
        self.assertIn("solo informativo (Quality Gate ERROR, 2 bug, 1 vulnerabilità già presenti)", info)
        self.assertIn("approvato", vo.checks_text({"sonar_report": {"passed": True}}))
        no = vo.checks_text({"checks_failed": True, "sonar_report": {
            "passed": False, "quality_gate": "ERROR", "bugs": 1, "vulnerabilities": 2,
            "failed_conditions": [{"metric": "coverage", "actual": "50", "comparator": "LT", "threshold": "80"}]}})
        self.assertIn("coverage è 50 (soglia LT 80)", no)
        self.assertIn("1 bug nel codice nuovo", no)
        self.assertIn("2 vulnerabilità", no)

    def test_senza_test_ne_sonar(self):
        self.assertTrue(vo.checks_text({"feedback": "segreto trovato"}).startswith("❌ Controlli falliti: segreto"))
        self.assertEqual(vo.checks_text({}), "✅ Controlli superati.")
        self.assertEqual(vo.checks_text({"checks_failed": True}), "❌ Controlli falliti.")


class FineNodoTest(unittest.TestCase):
    def fine(self, nodo, update, state=None):
        return vo._end_text(nodo, update, state)

    def test_product_manager(self):
        testo, _ = self.fine("Product_Manager", {"conversation": [{"content": '{"titolo": "x"}'}]})
        self.assertIn("correzioni", testo)
        testo, _ = self.fine("Product_Manager", {"conversation": [{"content": "Aggiungi il login. File: a.py"}]},
                             {"feedback": "x"})
        self.assertTrue(testo.startswith("📋 Correzione: "))
        testo, _ = self.fine("Product_Manager", {})
        self.assertIn("📋 Compito", testo)

    def test_qa_con_problemi_strutturati_e_testo(self):
        self.assertIn("approvato", self.fine("QA_Agent", {"approved": True})[0])
        self.assertIn("problema chiaro", self.fine("QA_Agent", {"issues": [{"problema": "problema chiaro qui"}]})[0])
        self.assertIn("rotto", self.fine("QA_Agent", {"issues": ["il login è rotto"]})[0])
        self.assertIn("manca", self.fine("QA_Agent", {"conversation": [{"content": "Bene così. Però manca il test."}]})[0])
        self.assertIn("apri il dettaglio", self.fine("QA_Agent", {"conversation": [{"content": "Tutto uguale."}]})[0])

    def test_context_builder(self):
        self.assertIn("e altri 2", self.fine("Context_Builder", {"selection": {"files": list("abcde")}})[0])
        self.assertIn("ha scelto i file", self.fine("Context_Builder", {})[0])

    def test_developer(self):
        with mock.patch.object(vo, "_diff_info", return_value={"files": [{"path": f"f{i}"} for i in range(5)]}):
            self.assertIn("e altri 2", self.fine("Developer_Agent", {"pr_url": "http://pr"}, {"head_sha": "a"})[0])
        with mock.patch.object(vo, "_diff_info", return_value={"files": ["a", "b", "c", "d"]}):
            self.assertIn("e altri 1", self.fine("Developer_Agent", {})[0])
        with mock.patch.object(vo, "_diff_info", return_value={}):
            self.assertIn("nessun file", self.fine("Developer_Agent", {})[0])
            self.assertIn("non ha funzionato", self.fine("Developer_Agent", {"edit_error": "blocco SEARCH sbagliato"})[0])
            _, extra = self.fine("Developer_Agent", {"pr_url": "http://pr"})
            self.assertEqual(extra["pr_url"], "http://pr")


if __name__ == "__main__":
    unittest.main()
