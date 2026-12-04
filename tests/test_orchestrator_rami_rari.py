"""orchestrator: lezioni, rete di sicurezza dei test, traduzioni, ricercatore e riga di comando (rami rari)."""
import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch


def nodi(**config):
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = config
    n.context, n.roles, n.publish, n.mobile_on, n.qa_checklist = {}, {}, False, False, True
    n.prompts = {}
    return n


class LezioniTest(unittest.TestCase):
    def test_seed_spento_e_con_errore(self):
        with mock.patch.object(orch.memory, "save_lesson") as salva:
            orch.seed_house_lessons({"memory": {"enabled": False}})
            salva.assert_not_called()
        with mock.patch.object(orch.memory, "save_lesson", side_effect=RuntimeError("no")) as salva, \
                self.assertLogs(orch.log, "WARNING"):
            orch.seed_house_lessons({"memory": {"enabled": True}})
        self.assertEqual(salva.call_count, len(orch.HOUSE_LESSONS))

    def test_nota_del_report_sonar(self):
        testo = orch.sonar_feedback({"quality_gate": "OK", "branch": "b", "note": "nota importante"})
        self.assertIn("nota importante", testo)
        self.assertIn("sul ramo b", testo)

    CFG = {"memory": {"enabled": True, "lessons": True}, "project": {"name": "P"}}

    def test_nessuna_lezione_se_spenta_o_senza_problemi(self):
        self.assertEqual(orch.learn({"memory": {"enabled": False}}, {}), [])
        self.assertEqual(orch.learn({"memory": {"enabled": True, "lessons": False}}, {}), [])
        with mock.patch.object(orch, "session_problems", return_value=[]):
            self.assertEqual(orch.learn(self.CFG, {}), [])

    def test_modelli_che_non_rispondono(self):
        with mock.patch.object(orch, "session_problems", return_value=["errore"]), \
                mock.patch.object(orch, "call_free_model", side_effect=orch.AllModelsFailed("giù")), \
                self.assertLogs(orch.log, "WARNING"):
            self.assertEqual(orch.learn(self.CFG, {"task": "t"}), [])

    def test_salva_le_lezioni_valide(self):
        risposta = json.dumps([{"quando": "scrivi X", "lezione": "fai Y"}, "non un dict", {"quando": "", "lezione": "z"},
                               {"quando": "senza esito", "lezione": "w"}])
        esiti = iter(["nuova", "nuova", None, None])
        with mock.patch.object(orch, "session_problems", return_value=["errore"]), \
                mock.patch.object(orch, "call_free_model", return_value=risposta), \
                mock.patch.object(orch.memory, "save_lesson", side_effect=lambda *a, **k: next(esiti)), \
                mock.patch.object(orch, "visual_office") as ufficio:
            salvate = orch.learn(self.CFG, {"task": "t", "session": "s"})
        self.assertEqual(len(salvate), 1)
        self.assertIn("(nuova)", salvate[0])
        ufficio.emit.assert_called_once()


class RetePerICicliTest(unittest.TestCase):
    def prova(self, **patches):
        n = nodi()
        n.publish = patches.pop("publish", False)
        stato = {"green_sha": "g", "head_sha": "h", "base_sha": "b", **patches.pop("stato", {})}
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(orch, "visual_office", mock.MagicMock()))
            pila.enter_context(mock.patch.object(orch.workspace, "only_new_tests_fail", return_value=patches.pop("nuovi", False)))
            pila.enter_context(mock.patch.object(orch.workspace, "is_ancestor", return_value=patches.pop("antenato", True)))
            pila.enter_context(mock.patch.object(orch.workspace, "reset_to", return_value=patches.pop("annullato", "diff")))
            pila.enter_context(mock.patch.object(n, "fail", side_effect=lambda s, f, **k: {"feedback": f, **k}, create=True))
            return n.safety_net(stato, Path("/wt"), {"output": "o", "failures": "f"})

    def test_senza_commit_verde_o_gia_li(self):
        self.assertIsNone(self.prova(stato={"green_sha": "", "base_sha": ""}))
        self.assertIsNone(self.prova(stato={"green_sha": "h"}))

    def test_solo_test_nuovi_che_falliscono(self):
        self.assertIsNone(self.prova(nuovi=True))

    def test_commit_rotto_gia_su_github(self):
        self.assertIsNone(self.prova(publish=True, stato={"published_sha": "p"}, antenato=False))

    def test_torna_al_commit_verde_e_taglia_il_diff(self):
        risultato = self.prova(annullato="x" * 7000)
        self.assertEqual(risultato["head_sha"], "g")
        self.assertIn("troncato", risultato["feedback"])
        self.assertIn("ANNULLATE", risultato["feedback"])


class TraduzioniERicercaTest(unittest.TestCase):
    def test_traduzione_chiede_al_developer(self):
        n = nodi()
        n.TRANSLATE_PROMPT = "traduci"
        with mock.patch.object(n, "ask", return_value="{}", create=True) as ask:
            self.assertEqual(n.translate_texts("ciao"), "{}")
        self.assertEqual(ask.call_args.args[0], orch.DEV)

    def test_ricercatore_senza_e_con_altro_modello(self):
        n = nodi()
        n.roles = {orch.RESEARCHER: {"max_tokens": 100}}
        with tempfile.TemporaryDirectory() as t:
            chiamate = []

            def run_research(task, run_dir, ask, say):
                say("passo")
                ask([{"role": "user", "content": "x"}])
                ask([{"role": "user", "content": "x"}], other_model=True)
                return {"useful": 1, "videos": 2, "path": "p", "report": "r"}

            def modello(messaggi, contesto, **limiti):
                chiamate.append(limiti)
                return "ok"

            with mock.patch.object(orch.research, "run_research", side_effect=run_research), \
                    mock.patch.object(orch, "call_free_model", side_effect=modello), \
                    mock.patch.object(orch, "visual_office") as ufficio, \
                    mock.patch.object(n, "skills_for", return_value="", create=True), \
                    mock.patch.object(n, "with_skills", side_effect=lambda m, g: m, create=True), \
                    mock.patch("builtins.print"):
                risultato = n.researcher({"run_dir": str(Path(t) / "r"), "task": "cerca"})
        self.assertTrue(risultato["approved"])
        self.assertEqual(len(chiamate[1]["chain"]), max(1, len(orch.model_gateway.MODEL_CHAIN) - 1))
        ufficio.emit.assert_called()


class RigaDiComandoTest(unittest.TestCase):
    def test_cartella_mancante_e_avvio(self):
        with mock.patch.object(orch.sys, "argv", ["o", "--project-path", "/non/esiste"]):
            with self.assertRaises(SystemExit):
                orch.main()
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(orch.sys, "argv", ["o", "--project-path", t, "--task", "fai", "--thread-id", "s1"]), \
                mock.patch.object(orch, "load_config", return_value={"workflow": {}, "project": {"name": "P"}}), \
                mock.patch.object(orch, "run") as run:
            orch.main()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[1:], ("fai", "s1"))


if __name__ == "__main__":
    unittest.main()
