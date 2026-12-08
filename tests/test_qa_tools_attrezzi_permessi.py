"""B37: il collaudatore del telefono usa solo gli attrezzi che gli sono stati dati, con argomenti nella forma giusta."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import qa_tools

CTX = qa_tools.ToolContext(project_path=Path("."))


def finti(**extra):
    """Attrezzi finti al posto di quelli veri: registrano chi viene chiamato."""
    chiamati = []

    def fa(nome):
        return lambda ctx, **args: chiamati.append((nome, args)) or {"ok": True, "nome": nome}

    nomi = ("interactive_mobile_test", "mobile_action_execute", "test_code_quality_sonar", "github_automation_tool")
    return chiamati, mock.patch.dict(qa_tools.TOOLS, {n: fa(n) for n in nomi}, **extra)


class ElencoPermessoTest(unittest.TestCase):
    def test_fuori_elenco_rifiutato_senza_chiamare(self):
        chiamati, patch = finti()
        with patch:
            esito = qa_tools.execute_tool("test_code_quality_sonar", "{}", CTX)
        self.assertEqual(esito, {"ok": False, "error": "attrezzo non permesso: test_code_quality_sonar"})
        self.assertEqual(chiamati, [])

    def test_github_rifiutato_anche_se_nell_elenco(self):
        chiamati, patch = finti()
        with patch:
            esito = qa_tools.execute_tool("github_automation_tool", '{"action": "push_files"}', CTX,
                                          permessi=["github_automation_tool"])
        self.assertEqual(esito["error"], "attrezzo non permesso: github_automation_tool")
        self.assertEqual(chiamati, [])

    def test_github_non_sta_nell_officina(self):
        self.assertNotIn("github_automation_tool", qa_tools.TOOLS)
        self.assertEqual(qa_tools.schemas("github_automation_tool"), [])

    def test_nome_sconosciuto_rifiutato(self):
        self.assertEqual(qa_tools.execute_tool("non_esiste", "{}", CTX, permessi=["non_esiste"])["error"],
                         "attrezzo non permesso: non_esiste")

    def test_elenco_di_partenza_sono_i_due_del_telefono(self):
        self.assertEqual(set(qa_tools.ATTREZZI_TELEFONO), {"interactive_mobile_test", "mobile_action_execute"})

    def test_attrezzo_senza_schema_rifiutato(self):
        chiamati = []
        with mock.patch.dict(qa_tools.TOOLS, {"senza_schema": lambda ctx: chiamati.append(1)}):
            esito = qa_tools.execute_tool("senza_schema", "{}", CTX, permessi=["senza_schema"])
        self.assertEqual(esito["error"], "attrezzo non permesso: senza_schema")
        self.assertEqual(chiamati, [])


class ArgomentiTest(unittest.TestCase):
    def rifiutato(self, nome, argomenti, parola):
        chiamati, patch = finti()
        with patch:
            esito = qa_tools.execute_tool(nome, argomenti, CTX)
        self.assertFalse(esito["ok"])
        self.assertIn(f"Argomenti non validi per {nome}", esito["error"])
        self.assertIn(parola, esito["error"])
        self.assertEqual(chiamati, [])

    def test_campo_in_piu(self):
        self.rifiutato("interactive_mobile_test", '{"goal": "x", "comando": "rm"}', "comando")

    def test_tipo_sbagliato(self):
        self.rifiutato("mobile_action_execute", {"action": "tap", "x": "dieci"}, "x")
        self.rifiutato("interactive_mobile_test", {"restart": 1}, "restart")
        self.rifiutato("mobile_action_execute", {"action": "tap", "duration_ms": True}, "duration_ms")
        self.rifiutato("mobile_action_execute", {"action": "tap", "duration_ms": 1.5}, "duration_ms")

    def test_campo_obbligatorio_mancante(self):
        self.rifiutato("mobile_action_execute", {"x": 1}, "action")

    def test_valore_fuori_elenco_o_fuori_misura(self):
        self.rifiutato("mobile_action_execute", {"action": "cancella"}, "action")
        self.rifiutato("mobile_action_execute", {"action": "swipe", "duration_ms": 10}, "duration_ms")
        self.rifiutato("mobile_action_execute", {"action": "swipe", "duration_ms": 99999}, "duration_ms")

    def test_json_rotto_o_non_oggetto(self):
        self.rifiutato("interactive_mobile_test", "{rotto", "JSON")
        chiamati, patch = finti()
        with patch:
            self.assertIn("oggetto JSON", qa_tools.execute_tool("interactive_mobile_test", "[1]", CTX)["error"])
        self.assertEqual(chiamati, [])

    def test_attrezzi_del_telefono_eseguiti_come_oggi(self):
        chiamati, patch = finti()
        with patch:
            primo = qa_tools.execute_tool("interactive_mobile_test", "", CTX)
            secondo = qa_tools.execute_tool("mobile_action_execute", json.dumps(
                {"action": "swipe", "x": 10, "y": 20.5, "direction": "up", "duration_ms": 400, "to_x": None}), CTX)
        self.assertEqual((primo["nome"], secondo["nome"]), ("interactive_mobile_test", "mobile_action_execute"))
        self.assertEqual(chiamati[1][1]["direction"], "up")

    def test_argomenti_che_la_funzione_non_conosce(self):
        with mock.patch.dict(qa_tools.TOOLS, {"interactive_mobile_test": lambda ctx: {"ok": True}}):
            esito = qa_tools.execute_tool("interactive_mobile_test", {"goal": "x"}, CTX)
        self.assertIn("Argomenti non validi per interactive_mobile_test", esito["error"])


class IspezioneMobileTest(unittest.TestCase):
    def test_il_modello_chiede_github_e_non_succede_niente(self):
        n = orch.HouseNodes.__new__(orch.HouseNodes)
        n.config = {"mobile": {"max_steps": 1}}
        n.context, n.roles, n.prompts = {}, {}, {orch.QA: "QA"}
        chiamata = {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {
            "name": "github_automation_tool", "arguments": '{"action": "push_files", "branch": "main"}'}}]}
        stato = {**orch.initial_state("compito", "s"), "worktree": "/tmp/wt"}
        github = mock.MagicMock()
        emessi = []
        with mock.patch.object(n, "mobile_target", return_value=(CTX, None)), \
                mock.patch.object(orch, "call_free_model_with_tools", side_effect=[chiamata]), \
                mock.patch.object(orch, "call_free_model", return_value='{"approved": false, "feedback": "x"}'), \
                mock.patch.object(qa_tools, "github_automation_tool", github), \
                mock.patch.object(qa_tools, "_github_repo", github), \
                mock.patch.object(orch, "close_mobile_session"), \
                mock.patch.object(orch.visual_office, "emit", side_effect=lambda *a, **k: emessi.append(k)), \
                redirect_stdout(io.StringIO()):
            n.mobile_inspection(stato, "istruzione", "prompt")
        github.assert_not_called()
        self.assertTrue(any("attrezzo non permesso: github_automation_tool" in k.get("detail", "") for k in emessi))


class TettoDallaCasaTest(unittest.TestCase):
    def test_tetto_letto_dalla_cartella_della_casa(self):
        repo = mock.MagicMock()
        repo.get_pulls.return_value.totalCount = 0
        ctx = qa_tools.ToolContext(project_path=Path("/p"), branch="b")
        visto = []
        with tempfile.TemporaryDirectory() as casa, tempfile.TemporaryDirectory() as altrove:
            prima = os.getcwd()
            os.chdir(altrove)
            try:
                with mock.patch.object(qa_tools, "HOUSE_DIR", Path(casa)), \
                        mock.patch.object(qa_tools, "_github_repo", return_value=repo), \
                        mock.patch("tools.pr_rifiuto.motivo_rifiuto", return_value=None), \
                        mock.patch("tools.testo_pr.controlla_pr", return_value=[]), \
                        mock.patch("tools.tetto_pr.leggi_tetto", side_effect=lambda d: visto.append(d) or 5), \
                        mock.patch("tools.tetto_pr.motivo_repo", return_value="pieno"):
                    esito = qa_tools.github_automation_tool(ctx, "open_pull_request", title="T")
            finally:
                os.chdir(prima)
        self.assertEqual(esito["error"], "PR non aperta: pieno")
        self.assertEqual(visto[0].parent, Path(casa) / "runs")


if __name__ == "__main__":
    unittest.main()
