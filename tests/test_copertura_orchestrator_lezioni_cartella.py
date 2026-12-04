"""Lezioni passate (tetto di caratteri, riga d'errore) e cartella di lavoro ricreata nel Context_Builder."""
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_qa_finto import nodi, stato


class LezioniTest(unittest.TestCase):
    def test_riga_errore_e_tetto_di_caratteri(self):
        n = nodi()
        n.config["memory"] = {"lessons_k": 3}
        n.config["project"] = {"name": "p"}
        forti = [{"id": "1", "text": "a" * 30}, {"id": "2", "text": "b" * 30}]
        with mock.patch.object(orch.memory, "strong_lessons", return_value=forti), \
                mock.patch.object(orch.memory, "lessons", return_value=[]), \
                mock.patch.object(orch.nota_errore, "riga_nota", return_value="\nRIGA-ERRORE"), \
                mock.patch.object(orch, "LESSONS_MAX_CHARS", 120), \
                mock.patch.object(orch, "visual_office", mock.MagicMock()):
            testo, ids = n.past_lessons({"session": "s"}, "q", orch.DEV)
        self.assertIn("RIGA-ERRORE", testo)
        self.assertEqual(ids, ["1"])


class CartellaRicreataTest(unittest.TestCase):
    def test_ricreata_si_dice_e_si_prosegue(self):
        n = nodi()
        n.config.update({"context": {"max_files": 2}, "github": {}, "sonar": {}})
        n.project_path = "/tmp/p"
        n.prompts = {orch.CTX: "ctx"}
        st = stato(branch="ai-house/s", session="s")
        with mock.patch.object(orch.ricrea_cartella_lavoro, "ricrea", return_value="ricreata") as r, \
                mock.patch.object(orch.ricrea_cartella_lavoro, "frase", return_value="cartella rifatta"), \
                mock.patch.object(orch, "visual_office", mock.MagicMock()) as vo, \
                mock.patch.object(orch.workspace, "repo_map", return_value=[{"path": "a.py", "bytes": 3}]), \
                mock.patch.object(orch.workspace, "git", return_value="a.py"), \
                mock.patch.object(orch.workspace, "keyword_fallback", return_value=["a.py"]), \
                mock.patch.object(n, "past_sessions", return_value="", create=True), \
                mock.patch.object(n, "ask", return_value='{"files": ["a.py"], "keywords": []}', create=True):
            update = n.context_builder(st)
        r.assert_called_once()
        self.assertEqual(update["selection"]["files"], ["a.py"])
        self.assertIn("cartella rifatta", str(vo.emit.call_args_list))

    def test_senza_ramo_si_riparte_da_zero(self):
        n = nodi()
        n.config.update({"context": {"max_files": 2}, "github": {}, "sonar": {}, "tests": {"command": "c", "timeout": 1},
                         "checks": {}})
        n.project_path = "/tmp/p"
        st = stato(session="s")
        with mock.patch.object(orch.ricrea_cartella_lavoro, "frase", return_value=""), \
                mock.patch.object(orch.ramo_base, "scelto", return_value="main"), \
                mock.patch.object(orch, "visual_office", mock.MagicMock()), \
                mock.patch.object(orch.workspace, "prepare_worktree", side_effect=orch.workspace.WorkspaceError("no")):
            with self.assertRaises(orch.InfraError):
                n.context_builder(st)


if __name__ == "__main__":
    unittest.main()
