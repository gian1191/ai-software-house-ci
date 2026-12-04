import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import pulizia_cestino


def _git(rami, pr_aperta=False, in_main=True):
    """Finto esegui: `rami` = riferimenti che esistono; cherry vuoto = in main, con «+» = lavoro nuovo."""
    def esegui(comando, **_):
        if comando[:3] == ["git", "rev-parse", "--verify"]:
            return SimpleNamespace(returncode=0 if comando[-1] in rami else 1, stdout="")
        if comando[:3] == ["gh", "pr", "list"] and "open" in comando:
            return SimpleNamespace(returncode=0, stdout='[{"number": 7}]' if pr_aperta else "[]")
        if comando[:2] == ["git", "cherry"]:
            return SimpleNamespace(returncode=0, stdout="" if in_main else "+ abc\n")
        return SimpleNamespace(returncode=1, stdout="")
    return esegui


class SessioneProtettaTest(unittest.TestCase):
    cwd = Path(".")

    def test_senza_ramo_non_e_protetta(self):
        self.assertFalse(pulizia_cestino.sessione_protetta("s1", self.cwd, _git(set())))

    def test_ramo_con_pr_aperta_e_protetta(self):
        self.assertTrue(pulizia_cestino.sessione_protetta("s1", self.cwd, _git({"ai-house/s1"}, pr_aperta=True)))

    def test_ramo_con_lavoro_non_in_main_e_protetta(self):
        self.assertTrue(pulizia_cestino.sessione_protetta("s1", self.cwd, _git({"origin/ai-house/s1"}, in_main=False)))

    def test_ramo_gia_in_main_non_e_protetta(self):
        self.assertFalse(pulizia_cestino.sessione_protetta("s1", self.cwd, _git({"ai-house/s1"})))


class DaSvuotareProtettaTest(unittest.TestCase):
    def test_cartella_con_sessione_protetta_resta(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            cestino = cwd / "runs" / "cestino-sessioni"
            (cestino / "20261110" / "vecchia-ok").mkdir(parents=True)
            (cestino / "20261110" / "lavoro-vivo").mkdir()
            (cestino / "20261111" / "vecchia-ok").mkdir(parents=True)
            trovate = pulizia_cestino.da_svuotare(cwd, "20261121", protetta=lambda n: n == "lavoro-vivo")
            self.assertEqual([c.name for c, _ in trovate], ["20261111"])


if __name__ == "__main__":
    unittest.main()
