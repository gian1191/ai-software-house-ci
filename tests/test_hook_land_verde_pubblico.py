"""Hook land_verde_pubblico e prova del verde: blocca land senza TEST_CMD o senza verde pubblico dello stesso commit."""
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import land_verde_pubblico as hook  # noqa: E402
from tools import verde_pubblico_prova as prova  # noqa: E402

LAND = 'RAMO_BASE=sviluppo TEST_CMD="/p/python -m unittest tests.x" tools/session_sync.sh land tema'


class TestLandVerdePubblico(unittest.TestCase):
    def _radice(self, tmp, acceso=True):
        (Path(tmp) / "runs").mkdir(exist_ok=True)
        if acceso:
            (Path(tmp) / "runs" / "controlli-pubblici.txt").write_text("1", encoding="utf-8")
        return tmp

    def test_non_land_passa(self):
        self.assertIsNone(hook.decidi("git status", ".", "abc"))

    def test_senza_test_cmd_blocca(self):
        esito = hook.decidi("tools/session_sync.sh land tema", ".", "abc")
        self.assertEqual(esito[0], "blocca")
        self.assertIn("TEST_CMD", esito[1])

    def test_senza_prova_blocca_e_con_prova_passa(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = self._radice(tmp)
            self.assertEqual(hook.decidi(LAND, radice, "abc123")[0], "blocca")
            prova.scrivi(Path(radice), "tema", "abc123")
            self.assertIsNone(hook.decidi(LAND, radice, "abc123"))
            self.assertEqual(hook.decidi(LAND, radice, "def456")[0], "blocca")  # commit nuovo: prova vecchia

    def test_il_messaggio_mostra_il_comando_con_il_ramo_vero(self):
        """Ordine S07: il land di una sessione è del ramo ai/<tema>, che ora ha il suo verde senza gemelli."""
        with tempfile.TemporaryDirectory() as tmp:
            motivo = hook.decidi(LAND, self._radice(tmp), "abc123")[1]
        self.assertIn("controlli_pubblici pr ai/tema <base>", motivo)
        self.assertNotIn("gemell", motivo.lower())

    def test_interruttore_spento_non_chiede_la_prova(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(hook.decidi(LAND, self._radice(tmp, acceso=False), "abc"))

    def test_tema_non_valido(self):
        with self.assertRaises(ValueError):
            prova.file_prova(Path("."), "../x")
        self.assertEqual(prova.main(["x"]), 2)


if __name__ == "__main__":
    unittest.main()
