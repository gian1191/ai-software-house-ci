import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


import sys

sys.path.insert(0, str(BASE))
from tools import revisore  # noqa: E402


class TestSonarRevisore(unittest.TestCase):
    def test_tema_con_opzioni_rifiutato(self):
        for tema in ("--output=x", "a;b", "a b", "", "../x"):
            with self.assertRaises(ValueError, msg=tema):
                revisore.diff_del_ramo(".", tema)

    def test_tema_buono_arriva_a_git(self):
        with self.assertRaises(RuntimeError):
            revisore.diff_del_ramo(".", "tema-che-non-esiste-12345")


if __name__ == "__main__":
    unittest.main()
