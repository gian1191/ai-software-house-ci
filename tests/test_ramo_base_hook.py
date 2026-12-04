import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "hooks"))
import comune  # noqa: E402


class RiferimentoHookTest(unittest.TestCase):
    def test_predefinito_main(self):
        with mock.patch.dict(os.environ, {}), mock.patch.object(comune.subprocess, "run", return_value=mock.Mock(stdout="")):
            os.environ.pop("RAMO_BASE", None)
            self.assertEqual(comune.riferimento(), "origin/main")

    def test_sviluppo(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            self.assertEqual(comune.riferimento(), "origin/sviluppo")

    def test_nome_strano_torna_a_main(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "x; rm"}):
            self.assertEqual(comune.riferimento(), "origin/main")


if __name__ == "__main__":
    unittest.main()
