"""Prove di quick_checks e checks di orchestrator: ogni controllo con risposte finte, senza git né test veri."""
import contextlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch


def nodi(**cfg):
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = {"checks": {"timeout": 5}, "tests": {"command": "pytest", "timeout": 5}, "mobile": {},
                "workflow": {}, "project": {"name": "P", "path": "/p"}, "github": {}, "sonar": {}}
    for chiave, valore in cfg.items():
        n.config[chiave] = valore
    n.context, n.roles, n.publish, n.mobile_on, n.prompts = {}, {}, False, False, {}
    n.noted_checks = set()
    return n


def stato(**extra):
    base = {**orch.initial_state("t", "s"), "worktree": "/tmp/wt", "base_sha": "base", "head_sha": "head", "cycle": 1}
    base.update(extra)
    return base


def ok(output="1 test ok"):
    return {"passed": True, "output": output, "command": "c", "exit_code": 0}


def ko(output="rotto"):
    return {"passed": False, "output": output, "command": "c", "exit_code": 1, "failures": ""}


class QuickChecksTest(unittest.TestCase):
    def corri(self, n=None, git_out="", secrets=(), problems=(), file_problems=(), comandi=None, runs=(),
              correggi=(), baseline=None, **patch):
        n = n or nodi()
        comandi = comandi or {}
        runs = list(runs)
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as pila:
            wt = Path(d)
            (wt / "a.py").write_text("x = 1\n")
            effetti = {
                "visual_office": mock.MagicMock(),
                "workspace": mock.MagicMock(
                    find_secrets=mock.MagicMock(return_value=list(secrets)),
                    git=mock.MagicMock(return_value=git_out),
                    static_problems=mock.MagicMock(side_effect=[list(problems), []]),
                    commit_all=mock.MagicMock(),
                    run_tests=mock.MagicMock(side_effect=lambda *a, **k: runs.pop(0))),
                "nomi_vicini": mock.MagicMock(correggi=mock.MagicMock(return_value=list(correggi))),
                "doppioni_python": mock.MagicMock(togli_doppioni=mock.MagicMock(return_value=("x = 1\n", []))),
                "riscrittura_sicura": mock.MagicMock(problemi_testo=mock.MagicMock(return_value=list(file_problems)),
                                                      feedback=mock.MagicMock(return_value="file difettosi")),
                "mypy_autofix": mock.MagicMock(correggi=mock.MagicMock(return_value=[])),
            }
            effetti.update(patch)
            for nome, finto in effetti.items():
                pila.enter_context(mock.patch.object(orch, nome, finto))
            pila.enter_context(mock.patch.object(n, "check_command", side_effect=lambda name, w: comandi.get(name, (None, ""))))
            esito = n.quick_checks(stato(baseline_checks=baseline or {}), wt)
            return esito, effetti, n

    def test_tutto_pulito_e_controlli_spenti(self):
        self.assertIsNone(self.corri()[0])
        n = nodi(checks={"secrets": False, "static": False})
        self.assertIsNone(self.corri(n)[0])

    def test_segreti(self):
        esito, _, _ = self.corri(secrets=[{"file": "a.py", "line": 1, "kind": "chiave"}])
        self.assertIn("Possibili segreti", esito)

    def test_analisi_statica(self):
        esito, _, _ = self.corri(problems=["a.py:1 errore"])
        self.assertIn("Analisi statica", esito)

    def test_refusi_corretti_in_automatico(self):
        esito, eff, _ = self.corri(problems=["a.py:1 refuso"], correggi=["nome"])
        self.assertIsNone(esito)
        eff["workspace"].commit_all.assert_called_once()

    def test_doppioni_tolti_nei_file_nuovi(self):
        doppioni = mock.MagicMock(togli_doppioni=mock.MagicMock(return_value=("x = 2\n", ["f"])))
        esito, eff, _ = self.corri(git_out="a.py", doppioni_python=doppioni)
        self.assertIsNone(esito)
        eff["workspace"].commit_all.assert_called_once()

    def test_difetti_nei_file(self):
        esito, _, _ = self.corri(git_out="a.py", file_problems=["troppo lungo"])
        self.assertEqual(esito, "file difettosi")

    def test_comando_superato_e_saltato(self):
        esito, eff, n = self.corri(comandi={"lint": ("ruff", "nota"), "typecheck": (None, "manca mypy")}, runs=[ok()])
        self.assertIsNone(esito)
        self.assertEqual(len(n.noted_checks), 2)

    def test_lint_fallito(self):
        esito, _, _ = self.corri(comandi={"lint": ("ruff", "")}, runs=[ko("E501")])
        self.assertIn("fallito", esito)

    def test_avvisi_vecchi_in_altri_file_non_bloccano(self):
        vecchi = mock.MagicMock(riguardano_file=mock.MagicMock(return_value=False))
        esito, _, _ = self.corri(comandi={"lint": ("ruff", "")}, runs=[ko()], baseline={"lint": False}, avvisi_vecchi=vecchi)
        self.assertIsNone(esito)

    def test_avvisi_vecchi_nei_file_toccati_bloccano(self):
        vecchi = mock.MagicMock(riguardano_file=mock.MagicMock(return_value=True),
                                solo_file_toccati=mock.MagicMock(return_value="solo i miei"))
        esito, _, _ = self.corri(comandi={"lint": ("ruff", "")}, runs=[ko()], baseline={"lint": False}, avvisi_vecchi=vecchi)
        self.assertIn("c'erano già prima", esito)

    def test_typecheck_corretto_da_mypy_autofix(self):
        pulizia = mock.MagicMock(pulisci_report=mock.MagicMock(side_effect=lambda r: r))
        autofix = mock.MagicMock(correggi=mock.MagicMock(return_value=["tipo"]))
        esito, eff, _ = self.corri(comandi={"typecheck": ("mypy", "")}, runs=[ko(), ok()], errori_puliti=pulizia, mypy_autofix=autofix)
        self.assertIsNone(esito)
        eff["workspace"].commit_all.assert_called_once()

    def test_typecheck_ancora_rotto_dopo_la_correzione(self):
        pulizia = mock.MagicMock(pulisci_report=mock.MagicMock(side_effect=lambda r: r))
        autofix = mock.MagicMock(correggi=mock.MagicMock(return_value=["tipo"]))
        esito, _, _ = self.corri(comandi={"typecheck": ("mypy", "")}, runs=[ko(), ko("ancora")],
                                 errori_puliti=pulizia, mypy_autofix=autofix)
        self.assertIn("Type check", esito)


class ChecksTest(unittest.TestCase):
    def corri(self, st=None, n=None, quick=None, install=None, setup=None, gate=None, mirato=None, tests=None,
              nessun_test=False, publish_sonar=None, dopo=(), **patch):
        n = n or nodi()
        n.fail = orch.HouseNodes.fail
        st = st or stato()
        runs = [r for r in (setup, gate, tests or ok()) if r is not None] + list(dopo)
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(orch.HouseNodes, "quick_checks", return_value=quick))
            pila.enter_context(mock.patch.object(orch, "visual_office", mock.MagicMock()))
            pila.enter_context(mock.patch.object(orch.workspace, "install_command", return_value=install))
            pila.enter_context(mock.patch.object(orch.workspace, "run_tests", side_effect=lambda *a, **k: runs.pop(0)))
            pila.enter_context(mock.patch.object(orch.test_mirati, "comando_mirato", return_value=mirato))
            pila.enter_context(mock.patch.object(orch.riscrittura_sicura, "nessun_test", return_value=nessun_test))
            pila.enter_context(mock.patch.object(orch, "test_code_quality_sonar",
                                                 return_value=publish_sonar or {"passed": True, "quality_gate": "OK"}))
            pila.enter_context(mock.patch.object(n, "safety_net", return_value=patch.pop("revert", None)))
            for nome, valore in patch.items():
                pila.enter_context(mock.patch.object(orch.HouseNodes, nome, valore))
            return n.checks(st)

    def test_errori_iniziali(self):
        self.assertIn("non sono state applicate", self.corri(stato(edit_error="boom"))["feedback"])
        self.assertIn("Nessuna modifica", self.corri(stato(head_sha="base"))["feedback"])
        self.assertEqual(self.corri(quick="segreti")["feedback"], "segreti")

    def test_installazione_dipendenze(self):
        r = self.corri(install="pip install", setup=ko("no pip"))
        self.assertIn("Installazione delle dipendenze non riuscita", r["feedback"])
        r = self.corri(install="pip install", setup=ok(), gate={"exit_code": 0, "output": ""})
        self.assertFalse(r["checks_failed"])

    def test_controllo_qualita_blocca(self):
        r = self.corri(gate={"exit_code": 1, "output": "S1234"})
        self.assertIn("Sonar segnala", r["feedback"])

    def test_test_mirati_e_suite_parziale(self):
        r = self.corri(gate={"exit_code": 0, "output": ""}, mirato="pytest a.py")
        self.assertTrue(r["suite_parziale"])
        self.assertNotIn("suite_sha", r)

    def test_zero_test_eseguiti(self):
        r = self.corri(gate={"exit_code": 0, "output": ""}, nessun_test=True)
        self.assertIn("nessuno", r["feedback"])

    def test_test_falliti(self):
        sig = {"exit_code": 0, "output": ""}
        self.assertIn("falliti", self.corri(gate=sig, tests=ko())["feedback"])
        self.assertEqual(self.corri(gate=sig, tests=ko(), revert={"feedback": "annullato", "checks_failed": True})["feedback"], "annullato")
        nota = self.corri(stato(baseline_tests={"passed": False}), gate=sig, tests=ko())
        self.assertFalse(nota["checks_failed"])
        self.assertIn("già prima", nota["test_report"]["note"])

    def test_build_mobile_e_criteri_di_uscita(self):
        sig = {"exit_code": 0, "output": ""}
        n = nodi(mobile={"build_command": "xcodebuild"})
        n.mobile_on = True
        r = self.corri(n=n, gate=sig, dopo=[ko("build rotta")])
        self.assertIn("build dell'app non riesce", r["feedback"])
        n = nodi(mobile={"build_command": "xcodebuild"}, workflow={"exit_criteria": ["c"]})
        n.mobile_on = True
        with mock.patch("tools.exit_criteria.run_exit_criteria", return_value=(False, "criterio mancato")):
            r = self.corri(n=n, gate=sig, dopo=[ok()])
        self.assertEqual(r["feedback"], "criterio mancato")

    def test_pipeline_separata_e_sonar(self):
        sig = {"exit_code": 0, "output": ""}
        n = nodi(workflow={"pipeline_separata": True})
        r = self.corri(n=n, gate=sig)
        self.assertIn("Test superati", r["conversation"][0]["content"])
        self.assertEqual(r["green_sha"], "head")
        r = self.corri(gate=sig)
        self.assertIn("Controlli superati", r["conversation"][0]["content"])
        r = self.corri(gate=sig, publish_sonar={"passed": False, "quality_gate": "ERROR", "failed_conditions": [], "issues": []})
        self.assertTrue(r["checks_failed"])
        self.assertIn("sonar_report", r)
        with self.assertRaises(orch.InfraError):
            self.corri(gate=sig, publish_sonar={"infra_error": "giù"})

    def test_con_pubblicazione_chiama_publish_and_wait(self):
        n = nodi()
        n.publish = True
        sig = {"exit_code": 0, "output": ""}
        with mock.patch.object(n, "publish_and_wait", return_value=mock.MagicMock()) as pub:
            self.corri(n=n, gate=sig)
        pub.assert_called_once()


if __name__ == "__main__":
    unittest.main()
