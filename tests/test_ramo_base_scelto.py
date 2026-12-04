import os
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

from tools import qa_tools, ramo_base


def _progetto(rami):
    """Un progetto git con un origin finto che ha i rami indicati."""
    import subprocess
    import tempfile
    cartella = tempfile.mkdtemp()
    esegui = lambda *a: subprocess.run(a, cwd=cartella, check=True, capture_output=True)  # noqa: E731
    esegui("git", "init", "-q", "-b", "main")
    esegui("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i")
    for ramo in rami:
        esegui("git", "update-ref", f"refs/remotes/origin/{ramo}", "HEAD")
    return cartella


class Scelto(unittest.TestCase):
    def test_senza_ramo_di_sviluppo_vale_la_configurazione(self):
        progetto = _progetto(["main"])
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}):
            self.assertEqual(ramo_base.scelto("main", progetto), "main")
            self.assertIsNone(ramo_base.scelto(None, progetto))
            self.assertEqual(ramo_base.scelto("main"), "main")

    def test_se_esiste_sviluppo_si_usa_quello(self):
        progetto = _progetto(["main", "sviluppo"])
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}):
            self.assertEqual(ramo_base.scelto("main", progetto), "sviluppo")
            self.assertEqual(ramo_base.scelto(None, progetto), "sviluppo")

    def test_altri_nomi_di_sviluppo(self):
        progetto = _progetto(["main", "develop"])
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}):
            self.assertEqual(ramo_base.scelto("main", progetto), "develop")

    def test_la_variabile_vince_su_tutto(self):
        progetto = _progetto(["main", "sviluppo"])
        with mock.patch.dict(os.environ, {"RAMO_BASE": "main"}):
            self.assertEqual(ramo_base.scelto("sviluppo", progetto), "main")

    def test_nome_non_valido_si_rifiuta(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "--brutto"}), self.assertRaises(ValueError):
            ramo_base.scelto("main")

    def test_il_file_della_casa_non_decide_per_gli_altri_progetti(self):
        progetto = _progetto(["main"])
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}), mock.patch.object(ramo_base, "_da_file", return_value="sviluppo"):
            self.assertEqual(ramo_base.scelto("main", progetto), "main")


class RamiProtetti(unittest.TestCase):
    def test_sviluppo_e_main_non_si_cancellano(self):
        from tools import pulizia_automatica
        for nome in ("main", "master", "sviluppo"):
            self.assertIn(nome, ramo_base.PROTETTI)
            self.assertIsNone(pulizia_automatica.decidi(nome, True, 100, False, False))

    def test_un_ramo_qualunque_senza_lavoro_si_cancella(self):
        from tools import pulizia_automatica
        self.assertEqual(pulizia_automatica.decidi("claude/x", True, 100, False, False)[0], "cancella")


class QaToolsUsaIlRamoBase(unittest.TestCase):
    def test_il_ramo_nasce_dal_ramo_base(self):
        repo = R(default_branch="main", create_git_ref=mock.Mock(), get_branch=mock.Mock())
        ctx = qa_tools.ToolContext(project_path=Path("."), github={"base_branch": "main"})
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            esito = qa_tools._create_branch(repo, ctx, "ai-house/x", "abc")
        self.assertEqual(esito["base"], "sviluppo")

    def test_senza_interruttore_resta_la_configurazione(self):
        repo = R(default_branch="main", create_git_ref=mock.Mock(), get_branch=mock.Mock())
        ctx = qa_tools.ToolContext(project_path=Path(_progetto(["main"])), github={})
        with mock.patch.dict(os.environ, {"RAMO_BASE": ""}):
            self.assertEqual(qa_tools._create_branch(repo, ctx, "ai-house/x", "abc")["base"], "main")

    def test_la_pr_si_apre_verso_il_ramo_base(self):
        pr = R(draft=False, html_url="u", number=7)
        repo = R(default_branch="main", owner=R(login="o"), create_pull=mock.Mock(return_value=pr),
                 get_pulls=mock.Mock(return_value=R(totalCount=0)))
        ctx = qa_tools.ToolContext(project_path=Path("."), github={"base_branch": "main"})
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}), \
                mock.patch.object(qa_tools, "_github_repo", return_value=repo):
            esito = qa_tools.github_automation_tool(ctx, "open_pull_request", branch="ai-house/x", title="Titolo chiaro",
                                                    summary="Modifica spiegata bene per chi la rilegge.")
        self.assertEqual(repo.create_pull.call_args.kwargs["base"], "sviluppo")
        self.assertTrue(esito["ok"])


class ContextBuilderUsaIlRamoBase(unittest.TestCase):
    def test_il_worktree_nasce_dal_ramo_base(self):
        import tempfile

        import orchestrator
        from tools import workspace

        visti = []

        def finto(progetto, cartella, ramo, base):
            visti.append(base)
            raise workspace.WorkspaceError("fermo qui")

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            config = orchestrator.load_config(Path(tmp))
            config["memory"]["enabled"] = False
            config["github"]["base_branch"] = "main"
            nodes = orchestrator.HouseNodes(config)
            stato = {**orchestrator.initial_state("Compito", "s"), "dev_task": "x"}
            with mock.patch.object(workspace, "prepare_worktree", finto), self.assertRaises(orchestrator.InfraError):
                nodes.context_builder(stato)
        self.assertEqual(visti, ["sviluppo"])


if __name__ == "__main__":
    unittest.main()
