import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tools import pulizia_rami_inutili as pri
from tools import ramo_superato as rs


def g(c, *a):
    return subprocess.run(["git", *a], cwd=c, check=True, capture_output=True, text=True).stdout


def scrivi(c, nome, testo, msg):
    f = Path(c) / nome
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(testo)
    g(c, "add", "-A")
    g(c, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)


def repo_con_ramo(file_ramo: str, file_main: str | None, nome="tools/m.py"):
    """main parte da `base`; il ramo r aggiunge `file_ramo`; poi main (se file_main) riscrive il file."""
    t = tempfile.TemporaryDirectory()
    c = t.name
    g(c, "init", "-q", "-b", "main")
    scrivi(c, "LEGGIMI", "x", "base")
    g(c, "checkout", "-qb", "r")
    scrivi(c, nome, file_ramo, "ramo")
    g(c, "checkout", "-q", "main")
    if file_main is not None:
        scrivi(c, nome, file_main, "main riscrive")
    g(c, "update-ref", "refs/remotes/origin/main", "main")
    return t, Path(c)


class RamoSuperatoTest(unittest.TestCase):
    def test_superato_se_main_ha_riscritto_e_non_manca_nessuna_funzione(self):
        t, c = repo_con_ramo("def a():\n    pass\n", "def a():\n    return 1\n\ndef b():\n    pass\n")
        self.addCleanup(t.cleanup)
        self.assertIn("(superato)", rs.ramo_superato("r", c))

    def test_resta_se_al_ramo_non_manca_niente_ma_main_non_ha_toccato_il_file(self):
        t, c = repo_con_ramo("def a():\n    pass\n", None)
        self.addCleanup(t.cleanup)
        self.assertIsNone(rs.ramo_superato("r", c))

    def test_superato_anche_con_funzione_rinominata_e_la_elenca(self):
        t, c = repo_con_ramo("def a():\n    pass\n\ndef solo_ramo():\n    pass\n", "def a():\n    return 1\n")
        self.addCleanup(t.cleanup)
        motivo = rs.ramo_superato("r", c)
        self.assertIn("solo_ramo", motivo)
        self.assertIn("(superato)", motivo)

    def test_resta_se_il_file_non_e_in_main(self):
        t, c = repo_con_ramo("def a():\n    pass\n", None, nome="tools/nuovo.py")
        self.addCleanup(t.cleanup)
        self.assertIsNone(rs.ramo_superato("r", c))

    def test_un_test_con_classi_diverse_non_blocca(self):
        t, c = repo_con_ramo("class VecchioTest:\n    pass\n", "class NuovoTest:\n    pass\n", nome="tests/test_m.py")
        self.addCleanup(t.cleanup)
        self.assertIn("(superato)", rs.ramo_superato("r", c))

    def test_ramo_inesistente_resta(self):
        t, c = repo_con_ramo("x", "y")
        self.addCleanup(t.cleanup)
        self.assertIsNone(rs.ramo_superato("non-esiste", c))


class MotivoTest(unittest.TestCase):
    def test_senza_pr_vecchio_e_superato_si_toglie(self):
        vecchio = int(time.time()) - 100 * 3600
        togli, lascia = pri._motivo_per_togliere("ai-house/x", vecchio, {}, [], "", lambda r: "x (superato)")
        self.assertEqual((togli, lascia), ("x (superato)", None))

    def test_meno_di_72_ore_resta(self):
        recente = int(time.time()) - 30 * 3600
        togli, lascia = pri._motivo_per_togliere("ai-house/x", recente, {}, [], "", lambda r: "x (superato)")
        self.assertIsNone(togli)

    def test_con_pr_aperta_resta_anche_se_superato(self):
        pr = [{"number": 1, "state": "OPEN", "headRefName": "ai-house/x"}]
        togli, _ = pri._motivo_per_togliere("ai-house/x", 0, {}, pr, "", lambda r: "x (superato)")
        self.assertIsNone(togli)

    def test_senza_funzione_superato_resta_come_prima(self):
        togli, lascia = pri._motivo_per_togliere("ai-house/x", 0, {}, [], "")
        self.assertIsNone(togli)
        self.assertIn("non cancello", lascia)


if __name__ == "__main__":
    unittest.main()
