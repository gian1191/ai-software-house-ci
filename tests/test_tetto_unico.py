import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests import test_orchestrator_controlli_finti
from tools import doc_prima_della_pr, pr_aperte, pr_da_rilavorare, qa_tools, sonar_copertura, tetto_pr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import tetto_pr_aperte as hook  # noqa: E402


def pr(ramo, base):
    return SimpleNamespace(head=SimpleNamespace(ref=ramo), base=SimpleNamespace(ref=base))


def evento(comando):
    return {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": "."}


class TettoRepoTest(unittest.TestCase):
    def test_pieno_senza_contare_la_promozione(self):
        elenco = [pr(f"ai-house/{n}", "sviluppo") for n in range(4)] + [pr("sviluppo", "main")]
        repo = SimpleNamespace(get_pulls=lambda state: elenco)
        self.assertIsNone(tetto_pr.motivo_repo(repo, 5))
        elenco.append(pr("claude/x", "main"))
        self.assertIn("5 PR già aperte", tetto_pr.motivo_repo(repo, 5))

    def test_github_muto_non_ferma(self):
        self.assertIsNone(tetto_pr.motivo_repo(object(), 5))


class HookTest(unittest.TestCase):
    def test_comandi_che_aprono(self):
        for comando in ("gh pr create --fill", "cd x && gh pr reopen 3",
                        "gh api repos/a/b/pulls -f title=x", "gh api -X POST repos/a/b/pulls --input f.json"):
            with self.subTest(comando=comando):
                self.assertTrue(hook.apre_una_pr(evento(comando)))

    def test_comandi_liberi(self):
        for comando in ("gh pr list", "gh api repos/a/b/pulls", "gh api repos/a/b/pulls/3/comments -f body=x",
                        "gh pr create --head sviluppo --base main --title t", "echo 'gh pr create'"):
            with self.subTest(comando=comando):
                self.assertFalse(hook.apre_una_pr(evento(comando)))

    def test_strumento_github(self):
        nome = "mcp__github__create_pull_request"
        self.assertTrue(hook.apre_una_pr({"tool_name": nome, "tool_input": {"head": "x", "base": "main"}}))
        self.assertFalse(hook.apre_una_pr({"tool_name": nome, "tool_input": {"head": "sviluppo", "base": "main"}}))

    def test_decisione(self):
        self.assertIsNone(hook.decidi(None, 5))
        self.assertIsNone(hook.decidi(4, 5))
        self.assertEqual(hook.decidi(5, 5)[0], "blocca")

    def test_evento_intero(self):
        self.assertIsNone(hook.da_evento(evento("ls")))
        with mock.patch.object(pr_aperte, "conta_ai_house", return_value=99):
            self.assertEqual(hook.da_evento(evento("gh pr create"))[0], "blocca")

    def test_come_programma(self):
        entrata = json.dumps({"hook_event_name": "PreToolUse", **evento("ls")})
        script = Path(hook.__file__)
        esito = subprocess.run([sys.executable, str(script)], input=entrata, capture_output=True, text=True, timeout=30)
        self.assertEqual(esito.returncode, 0)


class OrdineScrittoTest(unittest.TestCase):
    def test_si_chiude_solo_con_l_ordine_scritto(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t)
            (cartella / "rilavora-pr-1.txt").write_text("x", encoding="utf-8")
            (cartella / "rilavora-pr-2-spezzato").mkdir()
            self.assertEqual(set(pr_da_rilavorare.con_ordine({1: "a", 2: "b", 3: "c"}, cartella)), {1, 2})


class DocumentiPrimaTest(unittest.TestCase):
    def prova(self, file, cartelle=doc_prima_della_pr.CARTELLE):
        with tempfile.TemporaryDirectory() as t:
            lavoro = Path(t) / "Sessione-1" / "worktree"
            lavoro.mkdir(parents=True)
            for c in cartelle:
                (lavoro / c).mkdir(parents=True)
            with mock.patch("tools.doc_obbligatoria.file_cambiati_da", return_value=file):
                return doc_prima_della_pr.feedback(lavoro, "abc")

    def test_senza_documenti_torna_al_developer(self):
        testo = self.prova(["tools/a.py"])
        self.assertIn("docs/architettura/sessione-1-novita.md", testo)
        self.assertIn("docs/guida/sessione-1-novita.md", testo)

    def test_ne_manca_uno_solo(self):
        testo = self.prova(["tools/a.py", "docs/guida/x.md"])
        self.assertNotIn("docs/guida/sessione-1-novita.md", testo)

    def test_documenti_presenti_o_progetto_senza_cartelle(self):
        self.assertIsNone(self.prova(["tools/a.py", "docs/guida/x.md", "docs/architettura/y.md"]))
        self.assertIsNone(self.prova(["tools/a.py"], cartelle=()))


class AgganciTest(unittest.TestCase):
    def test_la_casa_non_apre_la_sesta_pr(self):
        repo = mock.MagicMock(default_branch="main")
        elenco = repo.get_pulls.return_value
        elenco.totalCount = 0
        elenco.__iter__.return_value = iter([pr(f"ai-house/{n}", "sviluppo") for n in range(99)])
        ctx = qa_tools.ToolContext(project_path=Path("/p"), apply_patches=True, branch="b")
        with mock.patch.object(qa_tools, "_github_repo", return_value=repo), \
                mock.patch("tools.pr_rifiuto.motivo_rifiuto", return_value=None), \
                mock.patch("tools.testo_pr.controlla_pr", return_value=[]):
            esito = qa_tools.github_automation_tool(ctx, "open_pull_request", title="Titolo")
        self.assertIn("PR non aperta: 99 PR già aperte", esito["error"])
        repo.create_pull.assert_not_called()

    def test_i_controlli_rapidi_chiedono_i_documenti(self):
        corri = test_orchestrator_controlli_finti.QuickChecksTest("test_segreti").corri
        finto = mock.MagicMock(return_value="mancano i documenti")
        with mock.patch("tools.doc_prima_della_pr.feedback", finto):
            self.assertEqual(corri()[0], "mancano i documenti")


class FileMoltoNominatoTest(unittest.TestCase):
    def test_nominato_da_tante_prove_non_e_senza_test(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "tests").mkdir()
            for n in range(70):
                (Path(t) / "tests" / f"test_{n}.py").write_text("import grosso\n", encoding="utf-8")
            (Path(t) / "grosso.py").write_text("x = 1\n", encoding="utf-8")
            (Path(t) / "solo.py").write_text("x = 1\n", encoding="utf-8")
            with mock.patch("tools.test_mirati.file_cambiati", return_value=["grosso.py", "solo.py"]):
                self.assertEqual(sonar_copertura.senza_test(Path(t), "base"), ["solo.py"])


if __name__ == "__main__":
    unittest.main()
