import os
import unittest
from unittest import mock

from tools import pr_superate, ramo_in_main, ramo_superato, sessioni_superate


def _registra(chiamate):
    def esegui(comando, *a, **k):
        chiamate.append(list(comando))
        return mock.Mock(returncode=1, stdout="", stderr="")
    return esegui


class PulizieSeguonoRamoBase(unittest.TestCase):
    def test_pr_superate_guarda_sviluppo(self):
        chiamate = []
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            pr_superate.contenuto_in_main("x", ".", _registra(chiamate))
        testo = str(chiamate)
        self.assertIn("origin/sviluppo", testo)
        self.assertNotIn("origin/main", testo)

    def test_sessioni_superate_guarda_sviluppo(self):
        chiamate = []
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            sessioni_superate.in_main_git("s", _registra(chiamate))
        self.assertIn("origin/sviluppo", str(chiamate))

    def test_predefinito_main(self):
        chiamate = []
        with mock.patch.dict(os.environ, {}), mock.patch("tools.ramo_base._da_file", return_value=""):
            os.environ.pop("RAMO_BASE", None)
            sessioni_superate.in_main_git("s", _registra(chiamate))
        self.assertIn("origin/main", str(chiamate))


if __name__ == "__main__":
    unittest.main()
