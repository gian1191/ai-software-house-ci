"""La rete di sicurezza con la regola della copertura: cosa annulla, cosa tiene, cosa resta bloccante."""
import contextlib
import unittest
from unittest import mock

import orchestrator as orch


def nodi():
    n = orch.HouseNodes.__new__(orch.HouseNodes)
    n.config = {"checks": {"timeout": 5}, "tests": {"command": "python copertura_totale.py", "timeout": 5},
                "mobile": {}, "workflow": {}, "project": {"name": "P", "path": "/p"}, "github": {}, "sonar": {}}
    n.context, n.roles, n.publish, n.mobile_on, n.prompts = {}, {}, False, False, {}
    n.noted_checks = set()
    return n


def esito(codice):
    return {"passed": codice == 0, "output": "FAIL: x", "command": "python copertura_totale.py",
            "exit_code": codice, "failures": ""}


class ReteCoperturaTest(unittest.TestCase):
    def corri(self, base, ora):
        n = nodi()
        stato = {**orch.initial_state("t", "s"), "worktree": "/tmp/wt", "base_sha": "base", "head_sha": "head",
                 "cycle": 1, "baseline_tests": esito(base)}
        spazio = mock.MagicMock(install_command=mock.MagicMock(return_value=None),
                                run_tests=mock.MagicMock(side_effect=[{"exit_code": 0}, esito(ora)]))
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(orch, "workspace", spazio))
            pila.enter_context(mock.patch.object(orch, "visual_office"))
            pila.enter_context(mock.patch.object(orch.test_mirati, "comando_mirato", return_value=None))
            pila.enter_context(mock.patch.object(n, "quick_checks", return_value=None))
            rete = pila.enter_context(mock.patch.object(n, "safety_net", return_value={"annullato": True}))
            return n.checks(stato), rete.called

    def test_sola_copertura_non_annulla_e_blocca(self):
        for base in (0, 3, 1):
            risultato, annullato = self.corri(base, 3)
            self.assertFalse(annullato)
            self.assertTrue(risultato["checks_failed"])
            self.assertEqual(risultato["green_sha"], "head")

    def test_prove_rotte_con_base_verde_si_annulla(self):
        for base in (0, 3):
            self.assertEqual(self.corri(base, 1), ({"annullato": True}, True))

    def test_base_rossa_resta_bloccante_senza_annullare(self):
        risultato, annullato = self.corri(1, 1)
        self.assertFalse(annullato)
        self.assertTrue(risultato["checks_failed"])


if __name__ == "__main__":
    unittest.main()
