"""La casa unisce la base: prove con repository git veri in una cartella temporanea."""
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import qa_tools, unisci_base, workspace


def git(cartella, *args):
    return subprocess.run(["git", *args], cwd=cartella, capture_output=True, text=True, check=True).stdout.strip()


class Repo(unittest.TestCase):
    """origin con «sviluppo»; il worktree è un clone sul ramo di lavoro."""

    PARTENZA = {"m.py": "def vecchia():\n    return 1\n", "d.txt": "uno\n"}

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        radice = Path(d.name)
        self.origine, self.wt = radice / "origine", radice / "wt"
        self.origine.mkdir()
        git(self.origine, "init", "--quiet", "-b", "sviluppo")
        self.identita(self.origine)
        self.partenza = self.salva(self.origine, self.PARTENZA)
        git(radice, "clone", "--quiet", str(self.origine), str(self.wt))
        self.identita(self.wt)
        git(self.wt, "checkout", "--quiet", "-b", "ai-house/X")

    @staticmethod
    def identita(cartella):
        git(cartella, "config", "user.email", "p@p")
        git(cartella, "config", "user.name", "p")

    @staticmethod
    def salva(cartella, file):
        for nome, testo in file.items():
            if testo is None:
                (cartella / nome).unlink()
            elif isinstance(testo, bytes):
                (cartella / nome).write_bytes(testo)
            else:
                (cartella / nome).write_text(testo)
        git(cartella, "add", "-A")
        git(cartella, "commit", "--quiet", "-m", "x")
        return git(cartella, "rev-parse", "HEAD")

    def toppa(self, oggetto, nome, **kw):
        t = mock.patch.object(oggetto, nome, **kw)
        finto = t.start()
        self.addCleanup(t.stop)
        return finto

    def prepara(self):
        """Ramo e base aggiungono cose diverse nello stesso punto dello stesso file."""
        ramo = self.salva(self.wt, {"m.py": "def vecchia():\n    return 1\n\ndef del_ramo():\n    return 2\n"})
        base = self.salva(self.origine, {"m.py": "def vecchia():\n    return 1\n\ndef della_base():\n    return 3\n",
                                         "altro.txt": "nuovo\n"})
        return ramo, base


RISOLTO = "def vecchia():\n    return 1\n\ndef del_ramo():\n    return 2\n\ndef della_base():\n    return 3\n"


class UnisciTest(Repo):
    def in_conflitto(self):
        self.ramo, self.base = self.prepara()
        return unisci_base.unisci(self.wt, "sviluppo")

    def test_conflitto_scritto_nel_file_e_commit_con_due_genitori(self):
        unione = self.in_conflitto()
        self.assertEqual((unione.base, unione.file), (self.base, ["m.py"]))
        self.assertEqual(git(self.wt, "rev-parse", "HEAD^1", "HEAD^2").split(), [self.ramo, self.base])
        testo = (self.wt / "m.py").read_text()
        self.assertIn(unisci_base.SEGNO_RAMO, testo)
        self.assertNotIn("<<<<<<<", testo)
        self.assertEqual((self.wt / "altro.txt").read_text(), "nuovo\n")
        chiesto = unisci_base.istruzione(self.wt, "sviluppo", unione)
        for pezzo in ("m.py", "ENTRAMBE", "def della_base", unisci_base.SEGNO_FINE):
            self.assertIn(pezzo, chiesto)
        self.assertIsNone(unisci_base.unisci(self.wt, "sviluppo"))

    def test_il_developer_risolve_con_un_blocco_search_replace(self):
        self.in_conflitto()
        testo = (self.wt / "m.py").read_text()
        pezzo = testo[testo.index(unisci_base.SEGNO_RAMO):testo.index(unisci_base.SEGNO_FINE) + len(unisci_base.SEGNO_FINE)]
        risposta = f"FILE: m.py\n<<<<<<< SEARCH\n{pezzo}\n=======\nx = 1\n>>>>>>> REPLACE\n"
        scartati = []
        modifiche = workspace.parse_edits(risposta, scartati)
        self.assertEqual((len(modifiche), scartati), (1, []))
        self.assertEqual(workspace.apply_edits_partial(self.wt, modifiche, [])[1], [])

    def test_non_passa_con_segni_o_con_qualcosa_di_perso(self):
        unione = self.in_conflitto()
        self.assertIn("restano righe", unisci_base.irrisolti(self.wt, unione.commit, unione.file))
        (self.wt / "m.py").write_text("def vecchia():\n    return 1\n\ndef del_ramo():\n    return 2\n")
        self.assertIn("della_base", unisci_base.irrisolti(self.wt, unione.commit, unione.file))
        (self.wt / "m.py").write_text("def (:\n")
        self.assertIn("del_ramo, della_base", unisci_base.irrisolti(self.wt, unione.commit, unione.file))
        (self.wt / "m.py").write_text(RISOLTO)
        self.assertIsNone(unisci_base.irrisolti(self.wt, unione.commit, unione.file))

    def test_senza_conflitti_e_secondo_genitore(self):
        pubblicato = self.salva(self.wt, {"mio.txt": "a\n"})
        base = self.salva(self.origine, {"suo.txt": "b\n"})
        unione = unisci_base.unisci(self.wt, "sviluppo")
        self.assertEqual(unione.file, [])
        self.assertIn("senza conflitti", unisci_base.istruzione(self.wt, "sviluppo", unione))
        self.assertEqual(unisci_base.secondo_genitore(self.wt, base, pubblicato), base)
        self.assertIsNone(unisci_base.secondo_genitore(self.wt, base, unione.commit))
        self.assertIsNone(unisci_base.secondo_genitore(self.wt, None, pubblicato))
        git(self.wt, "checkout", "--quiet", "-b", "senza-unione", pubblicato)
        self.assertIsNone(unisci_base.secondo_genitore(self.wt, base, pubblicato))

    def _annullata(self, mio, suo, protetti=None):
        testa = self.salva(self.wt, mio)
        self.salva(self.origine, suo)
        with self.assertRaises(unisci_base.ConflittoDaPersona):
            unisci_base.unisci(self.wt, "sviluppo", protetti)
        self.assertEqual(git(self.wt, "rev-parse", "HEAD"), testa)
        self.assertEqual(git(self.wt, "status", "--porcelain"), "")

    def test_file_protetto(self):
        self._annullata({"d.txt": "mio\n"}, {"d.txt": "suo\n"}, ["d.txt"])

    def test_cancellato_da_una_parte(self):
        self._annullata({"d.txt": "mio\n"}, {"d.txt": None})

    def test_binario(self):
        self._annullata({"d.txt": b"\x00\xff mio"}, {"d.txt": b"\x00\xfe suo"})

    def test_unione_che_git_non_comincia(self):
        self.salva(self.origine, {"nuovo.txt": "base\n"})
        (self.wt / "nuovo.txt").write_text("non salvato\n")
        with self.assertRaisesRegex(workspace.WorkspaceError, "non è riuscito"):
            unisci_base.unisci(self.wt, "sviluppo")
        self.assertEqual((self.wt / "nuovo.txt").read_text(), "non salvato\n")

    def test_identita_di_riserva_e_testi_strani(self):
        with mock.patch.object(workspace, "git", return_value=""):
            self.assertIn("user.name=Ai-Software-House", unisci_base._identita(self.wt))
        self.assertEqual(unisci_base.riscrivi_segni("=======\n>>>>>>> x"), "=======\n>>>>>>> x")
        self.assertEqual(unisci_base.nomi_definiti("def ("), set())
        self.assertEqual(unisci_base.blocchi(self.wt, ["manca.py"]), "")


def nodi():
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = {"checks": {"timeout": 5}, "tests": {"command": "pytest", "timeout": 5}, "mobile": {},
                "workflow": {}, "project": {"name": "P", "path": "/p"}, "github": {}, "sonar": {}}
    n.context, n.roles, n.publish, n.mobile_on, n.prompts, n.protected = {}, {}, False, False, {}, []
    n.noted_checks = set()
    return n


REPORT = {"passed": False, "quality_gate": "conflitto con la base", "conflitto": "sviluppo", "note": "n"}


class CasaTest(Repo):
    def setUp(self):
        super().setUp()
        self.n = nodi()
        self.toppa(orch, "visual_office")
        self.toppa(self.n, "protected_for", return_value=[])

    def stato(self, testa, **extra):
        return {**orch.initial_state("t", "s"), "worktree": str(self.wt), "base_sha": self.partenza,
                "head_sha": testa, "published_sha": testa, "cycle": 1,
                "selection": {"files": ["d.txt"], "keywords": ["k"]}, **extra}

    def test_sonar_unisce_la_base_e_lascia_i_file_al_developer(self):
        ramo, base = self.prepara()
        self.toppa(orch, "test_code_quality_sonar", return_value=dict(REPORT))
        esito = self.n.sonar(self.stato(ramo))
        self.assertEqual((esito["base_sha"], esito["unione_base"], esito["checks_failed"]), (base, base, True))
        self.assertEqual(esito["conflitti"], {"unione": esito["head_sha"], "file": ["m.py"]})
        self.assertEqual(esito["selection"]["files"], ["m.py", "d.txt"])
        self.assertIn(unisci_base.SEGNO, esito["feedback"])

    def test_gia_unita_resta_il_fallimento_normale(self):
        testa = self.salva(self.wt, {"mio.txt": "a\n"})
        self.toppa(orch, "test_code_quality_sonar", return_value=dict(REPORT))
        esito = self.n.sonar(self.stato(testa))
        self.assertTrue(esito["checks_failed"])
        self.assertNotIn("conflitti", esito)

    def test_unione_impossibile_ferma_la_sessione(self):
        testa = self.salva(self.wt, {"d.txt": "mio\n"})
        self.salva(self.origine, {"d.txt": None})
        self.toppa(orch, "test_code_quality_sonar", return_value=dict(REPORT))
        stato = self.stato(testa)
        with self.assertRaisesRegex(orch.InfraError, "Unione di origin/sviluppo"):
            self.n.sonar(stato)

    def test_controlli_fermi_finche_il_conflitto_resta(self):
        self.prepara()
        unione = unisci_base.unisci(self.wt, "sviluppo")
        veloci = self.toppa(self.n, "quick_checks", return_value=None)
        stato = self.stato(unione.commit, conflitti={"unione": unione.commit, "file": unione.file})
        self.assertIn("non è risolto", self.n.checks(stato)["feedback"])
        veloci.assert_not_called()

    def finti_controlli(self, passati, report):
        self.toppa(self.n, "quick_checks", return_value=None)
        self.toppa(orch.workspace, "install_command", return_value=None)
        esito = {"passed": passati, "output": "1 test ok", "command": "c", "exit_code": int(not passati), "failures": ""}
        self.toppa(orch.workspace, "run_tests", side_effect=[{"exit_code": 0}, esito])
        self.toppa(orch, "test_code_quality_sonar", return_value=report)

    def risolto(self, passati):
        self.prepara()
        unione = unisci_base.unisci(self.wt, "sviluppo")
        testa = self.salva(self.wt, {"m.py": RISOLTO})
        self.finti_controlli(passati, {"passed": True, "skipped": "no"})
        return self.stato(testa, conflitti={"unione": unione.commit, "file": unione.file}, green_sha=unione.commit)

    def test_test_rossi_non_buttano_la_risoluzione(self):
        stato = self.risolto(False)
        rete = self.toppa(self.n, "safety_net")
        with redirect_stdout(io.StringIO()):
            self.assertTrue(self.n.checks(stato)["checks_failed"])
        rete.assert_not_called()

    def test_test_verdi_chiudono_il_conflitto(self):
        stato = self.risolto(True)
        self.n.config["workflow"] = {"pipeline_separata": True}
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.n.checks(stato)["conflitti"], {})

    def test_controlli_con_nuovo_conflitto_uniscono(self):
        ramo, base = self.prepara()
        self.finti_controlli(True, dict(REPORT))
        with redirect_stdout(io.StringIO()):
            esito = self.n.checks(self.stato(ramo))
        self.assertEqual((esito["unione_base"], esito["conflitti"]["file"]), (base, ["m.py"]))

    def test_pubblica_con_il_secondo_genitore(self):
        ramo, base = self.prepara()
        unione = unisci_base.unisci(self.wt, "sviluppo")
        chiamate = {}

        def finto(ctx, azione, **k):
            chiamate[azione] = k
            return {"ok": True, "number": 1, "url": "u"}
        self.toppa(orch, "github_automation_tool", side_effect=finto)
        with redirect_stdout(io.StringIO()):
            self.n.publish_and_wait(self.stato(unione.commit, published_sha=ramo, unione_base=base), {})
        self.assertEqual(chiamate["push_files"]["merged"], base)
        self.assertNotIn("create_branch", chiamate)


class PushTest(unittest.TestCase):
    def test_due_genitori_anche_senza_file(self):
        repo = mock.MagicMock()
        repo.get_git_commit.side_effect = lambda sha: mock.MagicMock(tree="albero", nome=sha)
        repo.create_git_commit.return_value.sha = "nuovo"
        self.assertEqual(qa_tools._push_files(repo, "r", [], "m", merged="base")["commit"], "nuovo")
        genitori = repo.create_git_commit.call_args.args[2]
        self.assertEqual((len(genitori), genitori[1].nome), (2, "base"))
        repo.create_git_tree.assert_not_called()

    def test_il_tool_passa_il_secondo_genitore(self):
        ctx = qa_tools.ToolContext(project_path=Path("/p"), apply_patches=True, branch="b")
        with mock.patch.object(qa_tools, "_github_repo", return_value=object()), \
                mock.patch.object(qa_tools, "_push_files", return_value={"ok": True}) as push:
            qa_tools.github_automation_tool(ctx, "push_files", files=[{"path": "a"}], merged="base")
        self.assertEqual(push.call_args.kwargs, {"merged": "base"})


if __name__ == "__main__":
    unittest.main()
