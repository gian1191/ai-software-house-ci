import contextlib
import io
import runpy
import unittest
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_controlli_finti import ChecksTest, ko


class TestCasaNonApprovaCioCheSarebbeRifiutato(unittest.TestCase):
    def test_il_rifiuto_torna_allo_sviluppatore(self):
        aiuto = ChecksTest()
        for prove, verde in ((None, "head"), (ko(), None)):
            with mock.patch.object(orch.controlli_diff, "motivo", return_value="La pubblicazione rifiuterebbe: riga 28"):
                esito = aiuto.corri(gate={"exit_code": 0, "output": ""}, tests=prove)
            self.assertIn("riga 28" if verde else "", esito["feedback"])
            self.assertTrue(esito["checks_failed"])


class TestAvvioDaRiga(unittest.TestCase):
    def avvia(self, modulo, argomenti, entrata=""):
        with mock.patch("sys.argv", [modulo, *argomenti]), mock.patch("sys.stdin", io.StringIO(entrata)), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_module(modulo, run_name="__main__")
        return uscita.exception.code

    def test_uscite(self):
        self.assertEqual(self.avvia("tools.controlli_diff", []), 2)
        self.assertEqual(self.avvia("tools.land_esito", [], "tutto bene"), 1)


if __name__ == "__main__":
    unittest.main()
