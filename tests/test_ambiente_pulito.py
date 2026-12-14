"""K02: i comandi lanciati sul codice degli aiutanti non vedono le chiavi segrete."""
import contextlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ambiente_pulito, exit_criteria, revisore_controlli, workspace

SEGRETI = {"ANTHROPIC_API_KEY": "x", "REVISORE_CHIAVE": "y"}


class TestAmbientePulito(unittest.TestCase):
    def test_env_non_vede_le_chiavi_ne_la_home_vera(self):
        home_vera = os.path.expanduser("~")
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, SEGRETI):
            env = ambiente_pulito.ambiente(Path(casa))
            uscita = subprocess.run(["env"], env=env, capture_output=True, text=True, check=True).stdout
        for nome in SEGRETI:
            self.assertNotIn(nome, uscita)
        self.assertIn(f"HOME={casa}\n", uscita)
        self.assertNotIn(f"HOME={home_vera}\n", uscita)
        self.assertIn("CI=1", uscita)

    def test_solo_le_voci_ammesse(self):
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, SEGRETI):
            env = ambiente_pulito.ambiente(Path(casa))
        self.assertLessEqual(set(env), {"PATH", "LANG", "LC_ALL", "TMPDIR", "CI", "HOME", "NODE_DISABLE_COMPILE_CACHE"})
        self.assertEqual(env["CI"], "1")
        self.assertEqual(env["HOME"], str(casa))

    def test_node_non_usa_la_memoria_dei_programmi_gia_letti(self):
        # K62: Node non prende per buona la memoria lasciata nella cartella provvisoria da chiunque.
        voci = {"NODE_COMPILE_CACHE": "/tmp/memoria-avvelenata", "NODE_DISABLE_COMPILE_CACHE": "0"}
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, voci):
            env = ambiente_pulito.ambiente(Path(casa))
        self.assertEqual(env["NODE_DISABLE_COMPILE_CACHE"], "1")
        self.assertNotIn("NODE_COMPILE_CACHE", env)
        self.assertNotIn("NODE_COMPILE_CACHE", ambiente_pulito.VOCI_AMMESSE)

    def test_per_node_toglie_la_memoria_e_tiene_il_resto(self):
        # G14: una sola funzione per l'ambiente di Node fuori dal recinto.
        prima = {"NODE_COMPILE_CACHE": "/tmp/x", "PATH": "/bin", "ALTRO": "a", "NODE_DISABLE_COMPILE_CACHE": "0"}
        env = ambiente_pulito.per_node(prima)
        self.assertNotIn("NODE_COMPILE_CACHE", env)
        self.assertEqual(env["NODE_DISABLE_COMPILE_CACHE"], "1")
        self.assertEqual((env["PATH"], env["ALTRO"]), ("/bin", "a"))
        self.assertEqual(prima["NODE_COMPILE_CACHE"], "/tmp/x")  # l'ambiente di partenza non cambia

    def test_exit_criteria_non_passa_le_chiavi(self):
        with tempfile.TemporaryDirectory() as cartella, mock.patch.dict(os.environ, SEGRETI):
            ok, testo = exit_criteria.run_exit_criteria(cartella, ["env; exit 1"])
        self.assertFalse(ok)
        for nome in SEGRETI:
            self.assertNotIn(nome, testo)

    def test_revisore_non_passa_le_chiavi(self):
        with tempfile.TemporaryDirectory() as cartella, mock.patch.dict(os.environ, SEGRETI):
            _, uscita = revisore_controlli.esegui(["env"], cartella)
        for nome in SEGRETI:
            self.assertNotIn(nome, uscita)

    def test_run_tests_non_usa_la_home_vera(self):
        home_vera = os.path.expanduser("~")
        finto = lambda *a, **k: contextlib.nullcontext()  # noqa: E731
        with tempfile.TemporaryDirectory() as cartella, mock.patch.dict(os.environ, SEGRETI), \
                mock.patch.object(workspace.load_guard, "slot", finto):
            uscita = workspace.run_tests(Path(cartella), "env")["output"]
        for nome in SEGRETI:
            self.assertNotIn(nome, uscita)
        self.assertNotIn(f"HOME={home_vera}\n", uscita + "\n")


if __name__ == "__main__":
    unittest.main()
