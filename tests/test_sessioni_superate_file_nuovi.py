import unittest
from types import SimpleNamespace

from tools import sessioni_superate as sup


def _git(diff, presenti, codice_diff=0):
    def esegui(comando, **_):
        if comando[:2] == ["git", "cherry"]:
            return SimpleNamespace(returncode=0, stdout="+ aaa\n")
        if comando[:2] == ["git", "rev-parse"]:
            return SimpleNamespace(returncode=1, stdout="")
        if comando[:2] == ["gh", "pr"]:
            return SimpleNamespace(returncode=0, stdout="[]")
        if comando[:2] == ["git", "diff"]:
            return SimpleNamespace(returncode=codice_diff, stdout=diff)
        if comando[:2] in (["git", "ls-tree"], ["git", "show"]):
            return SimpleNamespace(returncode=1, stdout="")
        file = comando[-1].split(":", 1)[1]
        return SimpleNamespace(returncode=0 if file in presenti else 1, stdout="")

    return esegui


class TestFileNuoviGiaInMain(unittest.TestCase):
    def test_file_aggiunti_gia_in_main(self):
        diff = "A\ttools/a.py\nA\ttests/test_a.py\nM\ttools/b.py\n"
        self.assertTrue(sup.in_main_git("s1", esegui=_git(diff, {"tools/a.py", "tests/test_a.py"})))

    def test_un_file_aggiunto_manca_in_main(self):
        diff = "A\ttools/a.py\nA\ttests/test_a.py\n"
        self.assertFalse(sup.in_main_git("s1", esegui=_git(diff, {"tools/a.py"})))

    def test_nessun_file_aggiunto(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git("M\ttools/b.py\n", {"tools/b.py"})))

    def test_errore_di_git(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git("", set(), codice_diff=128)))


if __name__ == "__main__":
    unittest.main()
