import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_qa_finto import nodi


class CheckCommandTest(unittest.TestCase):
    def test_strumento_non_installato_si_salta_con_un_motivo(self):
        n = nodi(checks={})
        with mock.patch.object(orch.workspace, "auto_check", return_value={"missing": "ruff"}):
            comando, nota = n.check_command("lint", Path("."))
        self.assertIsNone(comando)
        self.assertIn("ruff", nota)
        self.assertIn("non è installato", nota)


if __name__ == "__main__":
    unittest.main()
